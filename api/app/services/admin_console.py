"""Admin console: look things up, finance export, review moderation, host deals, health.
Every state change writes an audit row in the same transaction."""

import csv
import io
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.dispute import Dispute
from app.models.email import EmailOutbox
from app.models.enums import (
    BookingStatus,
    CreditReason,
    DisputeStatus,
    EmailStatus,
    PaymentStatus,
    ProfileStatus,
    RefundStatus,
    ReportStatus,
    Role,
    SupportStatus,
)
from app.models.host_account import HostAccount
from app.models.job_status import JobStatus
from app.models.party import Party
from app.models.payment import Payment, WebhookEvent
from app.models.profile import Profile
from app.models.promo import CreditEntry
from app.models.refund import Refund
from app.models.review import Report, Review
from app.models.support import SupportTicket
from app.models.user import User
from app.schemas.admin import AdminUser
from app.schemas.console import (
    AdminBooking,
    AdminReview,
    AdminUserDetail,
    CommissionOut,
    Health,
    JobHealth,
    LedgerRow,
    UserBookingRow,
)
from app.services.admin_ops import _safe
from app.services.audit import write_audit
from app.workers.runner import discover_jobs, job_name

PAID = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)


def _uuid_or_none(text: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


async def _money_by_booking(
    session: AsyncSession, booking_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, tuple[PaymentStatus, int]], dict[uuid.UUID, int]]:
    """(latest payment status, paid) and refunded paise for each booking."""
    paid: dict[uuid.UUID, tuple[PaymentStatus, int]] = {}
    refunded: dict[uuid.UUID, int] = {}
    for i in range(0, len(booking_ids), 5000):  # a database allows only so many bound ids
        ids = booking_ids[i : i + 5000]
        for p in await session.scalars(
            select(Payment).where(Payment.booking_id.in_(ids)).order_by(Payment.created_at)
        ):
            _, so_far = paid.get(p.booking_id, (p.status, 0))
            paid[p.booking_id] = (p.status, so_far + (p.amount_paise if p.status in PAID else 0))
        for b, t in await session.execute(
            select(Refund.booking_id, func.sum(Refund.amount_paise))
            .where(Refund.booking_id.in_(ids), Refund.status == RefundStatus.processed)
            .group_by(Refund.booking_id)
        ):
            refunded[b] = int(t)
    return paid, refunded


async def search_bookings(
    session: AsyncSession, q: str | None, status: BookingStatus | None, limit: int
) -> list[AdminBooking]:
    query = (
        select(Booking, Party.title, Profile.username, User.email)
        .join(Party, Party.id == Booking.party_id)
        .join(User, User.id == Booking.guest_id)
        .join(Profile, Profile.user_id == Booking.guest_id)
    )
    if status:
        query = query.where(Booking.status == status)
    term = (q or "").strip()
    if term:
        by_id = _uuid_or_none(term)
        query = query.where(
            Booking.id == by_id
            if by_id
            else or_(
                User.email.icontains(term, autoescape=True),
                Profile.username.icontains(term, autoescape=True),
                Party.title.icontains(term, autoescape=True),
            )
        )
    rows = (
        await session.execute(query.order_by(Booking.created_at.desc(), Booking.id).limit(limit))
    ).all()
    paid, refunded = await _money_by_booking(session, [b.id for b, *_ in rows])
    return [
        AdminBooking(
            id=b.id,
            party_id=b.party_id,
            party_title=title,
            guest=name,
            guest_email=email,
            status=b.status,
            quantity=b.quantity,
            amount_paise=b.amount_paise,
            fee_paise=b.fee_paise,
            payment_status=paid[b.id][0] if b.id in paid else None,
            paid_paise=paid[b.id][1] if b.id in paid else 0,
            refunded_paise=refunded.get(b.id, 0),
            created_at=b.created_at,
        )  # fmt: skip
        for b, title, name, email in rows
    ]


async def _count(session: AsyncSession, query) -> int:  # type: ignore[no-untyped-def]
    return int((await session.execute(query)).scalar_one() or 0)


async def user_detail(session: AsyncSession, user_id: uuid.UUID) -> AdminUserDetail:
    row = (
        await session.execute(
            select(User, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Person not found.")
    u, p = row
    account = await session.get(HostAccount, user_id)
    mine = Booking.guest_id == user_id
    recent = (
        await session.execute(
            select(Booking, Party.title)
            .join(Party, Party.id == Booking.party_id)
            .where(mine)
            .order_by(Booking.created_at.desc())
            .limit(5)
        )
    ).all()
    my_ids = select(Booking.id).where(mine)
    paid = await _count(
        session,
        select(func.sum(Payment.amount_paise)).where(
            Payment.booking_id.in_(my_ids), Payment.status.in_(PAID)
        ),
    )
    back = await _count(
        session,
        select(func.sum(Refund.amount_paise)).where(
            Refund.booking_id.in_(my_ids), Refund.status == RefundStatus.processed
        ),
    )
    return AdminUserDetail(
        **AdminUser(
            id=u.id, username=p.username, email=u.email, full_name=p.full_name, role=u.role,
            status=p.status, verification_status=p.verification_status, is_host=p.is_host,
            strikes=p.strikes, created_at=u.created_at,
        ).model_dump(),
        phone_verified=u.phone_verified_at is not None,
        email_verified=u.email_verified_at is not None,
        city=p.city, credit_paise=p.credit_paise, rating_avg=p.rating_avg,
        rating_count=p.rating_count,
        bookings=await _count(session, select(func.count()).where(mine)),
        spent_paise=paid - back,
        parties_hosted=await _count(session, select(func.count()).where(Party.host_id == user_id)),
        open_reports_against=await _count(
            session,
            select(func.count()).where(
                Report.subject_id == user_id, Report.status == ReportStatus.open
            ),
        ),
        reports_filed=await _count(
            session, select(func.count()).where(Report.reporter_id == user_id)
        ),
        open_support_tickets=await _count(
            session,
            select(func.count()).where(
                SupportTicket.user_id == user_id, SupportTicket.status != SupportStatus.closed
            ),
        ),
        commission_bps_override=account.commission_bps_override if account else None,
        override_until=account.override_until if account else None,
        payout_handle=account.payout_handle if account else None,
        recent_bookings=[
            UserBookingRow(
                id=b.id, party_title=t, status=b.status, amount_paise=b.amount_paise,
                created_at=b.created_at,
            )
            for b, t in recent
        ],
    )  # fmt: skip


async def _profile(session: AsyncSession, user_id: uuid.UUID) -> Profile:
    p = await session.get(Profile, user_id, with_for_update=True)
    if p is None or p.status == ProfileStatus.deleted:
        raise ApiError(404, "not_found", "Person not found.")
    if await session.scalar(select(User.role).where(User.id == user_id)) == Role.admin:
        raise ApiError(403, "cannot_change_admin", "This is not allowed for admin accounts.")
    return p


async def grant_credit(
    session: AsyncSession, admin_id: uuid.UUID, user_id: uuid.UUID, paise: int, reason: str
) -> int:
    """Goodwill credit for the wallet (a late refund, a bad night). Returns the new balance."""
    p = await _profile(session, user_id)
    p.credit_paise += paise
    session.add(
        CreditEntry(
            user_id=user_id, delta_paise=paise, reason=CreditReason.admin_grant, note=reason[:120]
        )
    )
    await write_audit(
        session, admin_id, "user.credit", "user", user_id, {"paise": paise, "reason": reason}
    )
    return p.credit_paise


async def change_strikes(
    session: AsyncSession, admin_id: uuid.UUID, user_id: uuid.UUID, change: int, reason: str
) -> int:
    p = await _profile(session, user_id)
    if p.strikes + change < 0:
        raise ApiError(409, "no_strikes", "This person has no strikes to remove.")
    p.strikes += change
    await write_audit(
        session, admin_id, "user.strike" if change > 0 else "user.strike_removed", "user",
        user_id, {"strikes": p.strikes, "reason": reason},
    )  # fmt: skip
    return p.strikes


async def set_commission_deal(
    session: AsyncSession,
    admin_id: uuid.UUID,
    host_id: uuid.UUID,
    bps: int | None,
    days: int | None,
    reason: str,
) -> CommissionOut:
    """A launch offer for one host (pricing.fees_for_host reads it). It always has an end date."""
    p = await session.get(Profile, host_id)
    if p is None or not p.is_host:
        raise ApiError(404, "not_found", "Host not found.")
    account = await session.get(HostAccount, host_id)
    if account is None:
        account = HostAccount(user_id=host_id)
        session.add(account)
    account.commission_bps_override = bps
    account.override_until = clock.utcnow() + timedelta(days=days) if days else None
    await session.flush()
    await write_audit(
        session, admin_id, "host.commission_deal", "user", host_id,
        {"bps": bps, "days": days, "reason": reason},
    )  # fmt: skip
    return CommissionOut(
        commission_bps_override=account.commission_bps_override,
        override_until=account.override_until,
    )


# ---- finance ----


async def ledger(session: AsyncSession, days: int, limit: int | None) -> list[LedgerRow]:
    """Every payment that took money in the period, newest first, with the booking's refunds on
    one row only so the columns can be summed (the accountant's view)."""
    guest = aliased(Profile)
    since = clock.utcnow() - timedelta(days=days)
    query = (
        select(Payment, Party.title, guest.username)
        .join(Booking, Booking.id == Payment.booking_id)
        .join(Party, Party.id == Booking.party_id)
        .join(guest, guest.user_id == Booking.guest_id)
        .where(Payment.created_at >= since, Payment.status.in_(PAID))
        .order_by(Payment.created_at.desc(), Payment.id)
    )
    if limit:
        query = query.limit(limit)
    rows = (await session.execute(query)).all()
    refunded = (await _money_by_booking(session, list({p.booking_id for p, *_ in rows})))[1]
    out = []
    for p, title, name in rows:
        out.append(
            LedgerRow(
                payment_id=p.id,
                booking_id=p.booking_id,
                party_title=title,
                guest=name,
                status=p.status,
                amount_paise=p.amount_paise,
                refunded_paise=refunded.pop(p.booking_id, 0),  # once per booking: sums stay true
                created_at=p.created_at,
            )
        )
    return out


async def ledger_csv(session: AsyncSession, admin_id: uuid.UUID, days: int) -> str:
    rows = await ledger(session, days, None)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        ["date", "payment_id", "booking_id", "party", "guest", "status", "paid", "refunded"]
    )  # rupees
    for r in rows:
        w.writerow(
            [
                r.created_at.isoformat(), r.payment_id, r.booking_id, _safe(r.party_title),
                _safe(r.guest), r.status.value, f"{r.amount_paise / 100:.2f}",
                f"{r.refunded_paise / 100:.2f}",
            ]
        )  # fmt: skip
    await write_audit(session, admin_id, "ledger.export", "ledger", "csv", {"rows": len(rows)})
    return out.getvalue()


# ---- reviews ----


async def list_reviews(session: AsyncSession, q: str | None, limit: int) -> list[AdminReview]:
    author, subject = aliased(Profile), aliased(Profile)
    query = (
        select(Review, Party.title, author.username, subject.username)
        .join(Party, Party.id == Review.party_id)
        .join(author, author.user_id == Review.author_id)
        .join(subject, subject.user_id == Review.subject_id)
    )
    term = (q or "").strip()
    if term:
        query = query.where(
            or_(
                Review.text.icontains(term, autoescape=True),
                author.username.icontains(term, autoescape=True),
                subject.username.icontains(term, autoescape=True),
                Party.title.icontains(term, autoescape=True),
            )
        )
    rows = await session.execute(query.order_by(Review.created_at.desc(), Review.id).limit(limit))
    return [
        AdminReview(
            id=r.id,
            party_title=t,
            author=a,
            subject=s,
            role=r.role,
            stars=r.stars,
            text=r.text,
            created_at=r.created_at,
        )  # fmt: skip
        for r, t, a, s in rows.all()
    ]


async def delete_review(
    session: AsyncSession, admin_id: uuid.UUID, review_id: uuid.UUID, reason: str
) -> None:
    """Remove an abusive or fake review. The person's average is recomputed from what is left,
    and the audit row keeps the text that was removed."""
    r = await session.get(Review, review_id)
    if r is None:
        raise ApiError(404, "not_found", "Review not found.")
    snapshot = {"text": r.text, "stars": r.stars, "author": str(r.author_id), "reason": reason}
    subject_id = r.subject_id
    await session.delete(r)
    await session.flush()
    avg, count = (
        await session.execute(
            select(func.avg(Review.stars), func.count()).where(Review.subject_id == subject_id)
        )
    ).one()
    subject = await session.get(Profile, subject_id)
    assert subject is not None
    subject.rating_avg, subject.rating_count = round(float(avg or 0), 2), int(count)
    await write_audit(session, admin_id, "review.delete", "review", review_id, snapshot)


# ---- health ----


def job_state(row: JobStatus | None, every: float, now: datetime) -> str:
    """ok, late (missed several turns: the worker is down or stuck), failing (its last go failed),
    or never (it has not reported at all)."""
    if row is None or (row.last_ok_at is None and row.last_error_at is None):
        return "never"
    if row.last_error_at and (row.last_ok_at is None or row.last_error_at > row.last_ok_at):
        return "failing"
    last = max(t for t in (row.last_ok_at, row.last_error_at) if t is not None)
    return "late" if (now - last).total_seconds() > 3 * every + 60 else "ok"


async def job_health(session: AsyncSession, now: datetime) -> list[JobHealth]:
    rows = {r.name: r for r in await session.scalars(select(JobStatus))}
    out = []
    for every, job in discover_jobs():
        name = job_name(job)
        r = rows.get(name)
        out.append(
            JobHealth(
                name=name,
                every_seconds=every,
                state=job_state(r, every, now),
                last_ok_at=r.last_ok_at if r else None,
                last_error_at=r.last_error_at if r else None,
                last_error=r.last_error if r else None,
                runs=r.runs if r else 0,
            )
        )
    return sorted(out, key=lambda j: j.name)


async def health(session: AsyncSession) -> Health:
    now, s = clock.utcnow(), get_settings()
    last_error = await session.scalar(
        select(EmailOutbox.last_error)
        .where(EmailOutbox.status == EmailStatus.failed)
        .order_by(EmailOutbox.created_at.desc())
        .limit(1)
    )
    return Health(
        environment=s.environment,
        payment_provider=s.payment_provider,
        jobs_enabled=s.run_jobs,
        email_configured=bool(s.smtp_host),
        last_webhook_at=await session.scalar(select(func.max(WebhookEvent.created_at))),
        webhooks_24h=await _count(
            session,
            select(func.count()).where(WebhookEvent.created_at >= now - timedelta(hours=24)),
        ),
        emails_pending=await _count(
            session, select(func.count()).where(EmailOutbox.status == EmailStatus.pending)
        ),
        emails_failed=await _count(
            session, select(func.count()).where(EmailOutbox.status == EmailStatus.failed)
        ),
        last_email_error=last_error,
        stale_holds=await _count(
            session,
            select(func.count()).where(
                Booking.status == BookingStatus.pending_payment,
                Booking.hold_expires_at < now - timedelta(minutes=10),
            ),
        ),
        open_chargebacks=await _count(
            session, select(func.count()).where(Dispute.status == DisputeStatus.open)
        ),
        jobs=await job_health(session, now),
    )
