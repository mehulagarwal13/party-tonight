"""Admin tools. Every state change here writes an audit row in the same transaction."""

import csv
import io
import logging
import uuid

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.audit import AuditLog
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    NotificationKind,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    ProfileStatus,
    RefundReason,
    ReportStatus,
    Role,
)
from app.models.host_account import HostAccount
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.review import Report
from app.models.user import RefreshToken, User
from app.schemas.admin import (
    AdminPayout,
    AdminReport,
    AdminUser,
    AuditRow,
    RefundAllOut,
    RefundOut,
    TakedownOut,
)
from app.services import bookings, host_cancel, promotions, refunds, settings
from app.services.audit import write_audit
from app.services.host_trust import attendance
from app.services.notifications import send_notification
from app.services.payouts import party_money, party_remaining, release_terms
from app.services.reviews import has_open_report

log = logging.getLogger("admin")


async def search_users(session: AsyncSession, q: str | None, limit: int = 50) -> list[AdminUser]:
    query = select(User, Profile).join(Profile, Profile.user_id == User.id)
    if q and q.strip():
        term = q.strip()
        query = query.where(
            or_(
                User.email.icontains(term, autoescape=True),
                Profile.username.icontains(term, autoescape=True),
                Profile.full_name.icontains(term, autoescape=True),
            )
        )
    rows = await session.execute(query.order_by(User.created_at.desc(), User.id).limit(limit))
    return [
        AdminUser(
            id=u.id,
            username=p.username,
            email=u.email,
            full_name=p.full_name,
            role=u.role,
            status=p.status,
            verification_status=p.verification_status,
            is_host=p.is_host,
            strikes=p.strikes,
            created_at=u.created_at,
        )  # fmt: skip
        for u, p in rows.all()
    ]


async def set_suspended(
    session: AsyncSession, admin_id: uuid.UUID, user_id: uuid.UUID, *, suspend: bool, reason: str
) -> None:
    """One switch for everything: a suspended person cannot sign in, book or host (the same profile
    status is checked on every request), and their live listings drop out of the feed."""
    row = (
        await session.execute(
            select(User, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Person not found.")
    user, profile = row
    if user.role == Role.admin or user.id == admin_id:
        raise ApiError(403, "cannot_suspend", "Admins cannot be suspended.")
    wanted = ProfileStatus.suspended if suspend else ProfileStatus.active
    if profile.status == wanted:
        raise ApiError(409, "no_change", "The account is already in that state.")
    profile.status = wanted
    if suspend:  # end every signed-in session as well as blocking new ones
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=clock.utcnow())
        )
    if suspend:  # a suspended host's coming parties are cancelled and every guest is refunded
        try:
            async with session.begin_nested():
                await _take_down_upcoming(session, user_id, "The host's account was suspended.")
        except ApiError:
            # The suspension must stand even if a refund fails; the lifecycle job retries the
            # clean-up every minute (cancel_parties_of_suspended_hosts).
            log.exception("Could not take down the parties of %s now", user_id)
    await write_audit(
        session,
        admin_id,
        "user.suspend" if suspend else "user.unsuspend",
        "user",
        user_id,
        {"reason": reason},
    )


async def _take_down_upcoming(session: AsyncSession, host_id: uuid.UUID, reason: str) -> int:
    """Cancel and refund every party of this host that has not started. Returns guests refunded."""
    now = clock.utcnow()
    upcoming = (
        await session.scalars(
            select(Party).where(
                Party.host_id == host_id,
                Party.status.in_([PartyStatus.live, PartyStatus.in_review]),
                (Party.start_at.is_(None)) | (Party.start_at > now),
            )
        )
    ).all()
    guests = 0
    for party in upcoming:
        guests += len(await host_cancel.cancel_all_bookings(session, party, reason))
    await session.flush()
    return guests


async def take_down_party(
    session: AsyncSession, admin_id: uuid.UUID, party_id: uuid.UUID, reason: str
) -> TakedownOut:
    """Admin removes a fake or unsafe listing that has not started: it is cancelled, every guest is
    refunded in full and the host gets a strike. One transaction, so it is all or nothing."""
    party = await session.get(Party, party_id)
    if party is None:
        raise ApiError(404, "not_found", "Party not found.")
    if party.status not in (PartyStatus.live, PartyStatus.in_review):
        raise ApiError(409, "not_cancellable", "Only a live or in-review party can be taken down.")
    if (
        party.status == PartyStatus.live
        and party.start_at is not None
        and party.start_at <= clock.utcnow()
    ):
        raise ApiError(409, "already_started", "This party has started. Refund its guests instead.")
    guests = len(await host_cancel.cancel_all_bookings(session, party, reason))
    profile = await session.get(Profile, party.host_id)
    assert profile is not None
    profile.strikes += 1
    await session.flush()
    await write_audit(
        session, admin_id, "party.takedown", "party", party_id, {"reason": reason, "guests": guests}
    )
    return TakedownOut(guests_refunded=guests, strikes=profile.strikes)


async def refund_party_as_admin(
    session: AsyncSession, admin_id: uuid.UUID, party_id: uuid.UUID, reason: str
) -> RefundAllOut:
    """Refund every paid guest of a party in full (a party that did not happen). Safe to repeat."""
    party = await session.get(Party, party_id)
    if party is None:
        raise ApiError(404, "not_found", "Party not found.")
    paid = (
        await session.scalars(
            select(Booking).where(
                Booking.party_id == party_id,
                Booking.status.in_(
                    [BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed]
                ),
                # IN, not a join with DISTINCT: Postgres cannot compare a row that has a JSON column
                Booking.id.in_(
                    select(Payment.booking_id).where(
                        Payment.status.in_(
                            [PaymentStatus.captured, PaymentStatus.partially_refunded]
                        )
                    )
                ),
            )
        )
    ).all()
    results = [await _refund_and_close(session, b) for b in paid]
    total = sum(r.amount_paise for r in results)
    await write_audit(
        session, admin_id, "party.refund_all", "party", party_id,
        {"reason": reason, "bookings": len(results), "paise": total},
    )  # fmt: skip
    return RefundAllOut(bookings_refunded=len(results), refunded_paise=total)


async def release_held_payout(
    session: AsyncSession, admin_id: uuid.UUID, payout_id: uuid.UUID, reason: str
) -> None:
    """Admin decides a held payout (a party with no check-ins) is genuine and releases it.
    A payout paused by an open report cannot be released here: resolve the report instead."""
    payout = await session.get(Payout, payout_id)
    if payout is None:
        raise ApiError(404, "not_found", "Payout not found.")
    if payout.status != PayoutStatus.held:
        raise ApiError(409, "not_held", "Only a held payout can be released here.")
    host = await session.get(Profile, payout.host_id)
    if host is None or host.status != ProfileStatus.active:
        raise ApiError(409, "host_not_active", "The host account is not active.")
    if await has_open_report(session, payout.party_id):
        raise ApiError(409, "report_open", "Resolve the open report first.")
    # Pay what is owed NOW (refunds since the hold are taken off), never a stale amount.
    now_owed = (await party_money(session, [payout.party_id])).get(payout.party_id)
    left = (await party_remaining(session, [payout.party_id])).get(payout.party_id, 0)
    terms = release_terms(now_owed, left, await settings.get_int(session, "tds_bps"))
    flipped = await session.execute(
        update(Payout)
        .where(Payout.id == payout_id, Payout.status == PayoutStatus.held)
        .values(status=PayoutStatus.released, released_at=clock.utcnow(), **terms)
    )
    if flipped.rowcount == 0:  # type: ignore[attr-defined]
        raise ApiError(409, "not_held", "Only a held payout can be released here.")
    await write_audit(session, admin_id, "payout.release", "payout", payout_id, {"reason": reason})


async def audit_log(session: AsyncSession, action: str | None, limit: int = 100) -> list[AuditRow]:
    q = select(AuditLog, Profile.username).join(Profile, Profile.user_id == AuditLog.actor_id)
    if action:
        q = q.where(AuditLog.action == action)
    rows = await session.execute(
        q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    )
    return [
        AuditRow(
            id=a.id,
            actor=name,
            action=a.action,
            target_type=a.target_type,
            target_id=a.target_id,
            data=a.data,
            created_at=a.created_at,
        )
        for a, name in rows.all()
    ]


async def list_reports(session: AsyncSession, status: ReportStatus | None) -> list[AdminReport]:
    reporter = select(Profile.user_id, Profile.username).subquery("reporter")
    subject = select(Profile.user_id, Profile.username).subquery("subject")
    q = (
        select(Report, reporter.c.username, subject.c.username, Party.title)
        .join(reporter, reporter.c.user_id == Report.reporter_id)
        .outerjoin(subject, subject.c.user_id == Report.subject_id)
        .outerjoin(Party, Party.id == Report.party_id)
    )
    if status:
        q = q.where(Report.status == status)
    rows = await session.execute(
        q.order_by(Report.urgent.desc(), Report.created_at.desc(), Report.id).limit(200)
    )
    return [
        AdminReport(
            id=r.id,
            category=r.category,
            details=r.details,
            urgent=r.urgent,
            status=r.status,
            reporter=by,
            subject=about,
            party_id=r.party_id,
            party_title=title,
            created_at=r.created_at,
            admin_notes=r.admin_notes,
        )  # fmt: skip
        for r, by, about, title in rows.all()
    ]


async def resolve_report(
    session: AsyncSession, admin_id: uuid.UUID, report_id: uuid.UUID, outcome: str, notes: str
) -> None:
    report = await session.get(Report, report_id)
    if report is None:
        raise ApiError(404, "not_found", "Report not found.")
    if report.status != ReportStatus.open:
        raise ApiError(409, "already_closed", "This report is already closed.")
    report.status = ReportStatus.resolved if outcome == "resolved" else ReportStatus.dismissed
    report.admin_notes = notes
    await write_audit(session, admin_id, f"report.{outcome}", "report", report_id, {"notes": notes})


async def _refund_and_close(session: AsyncSession, booking: Booking) -> refunds.RefundResult:
    """Refund in full and mark the booking refunded. The status flip is conditional, so a guest
    cancelling at the same moment cannot also release the seat a second time.

    The booking row is locked first (Postgres), so a guest cancel in flight either finishes before
    this reads the status (and this refunds only what is left) or waits and then finds it
    refunded: never two gateway refunds computed from the same "nothing refunded yet"."""
    await session.refresh(booking, with_for_update=True)
    previous = booking.status
    result = await refunds.refund_booking(session, booking.id, RefundReason.admin)
    if previous in (
        BookingStatus.confirmed,
        BookingStatus.checked_in,
        BookingStatus.completed,
    ):
        flipped = await session.execute(
            update(Booking)
            .where(Booking.id == booking.id, Booking.status == previous)
            .values(status=BookingStatus.refunded)
        )
        if flipped.rowcount:  # type: ignore[attr-defined]
            await session.refresh(booking)
            await promotions.release(session, booking)  # the party did not happen for them
        if flipped.rowcount and previous == BookingStatus.confirmed:  # type: ignore[attr-defined]
            await session.execute(  # a confirmed seat goes back on sale
                update(TicketTier)
                .where(TicketTier.id == booking.tier_id, TicketTier.sold >= booking.quantity)
                .values(sold=TicketTier.sold - booking.quantity)
            )
            await bookings.offer_next(session, booking.tier_id)
    return result


async def refund_booking_as_admin(
    session: AsyncSession, admin_id: uuid.UUID, booking_id: uuid.UUID, reason: str
) -> RefundOut:
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise ApiError(404, "not_found", "Booking not found.")
    result = await _refund_and_close(session, booking)
    await write_audit(
        session,
        admin_id,
        "booking.refund",
        "booking",
        booking_id,
        {"reason": reason, "paise": result.amount_paise},
    )
    return RefundOut(booking_id=booking_id, refunded_paise=result.amount_paise)


async def list_payouts(session: AsyncSession) -> list[AdminPayout]:
    rows = await session.execute(
        select(Payout, Party, Profile.username, HostAccount.payout_handle)
        .join(Party, Party.id == Payout.party_id)
        .join(Profile, Profile.user_id == Payout.host_id)
        .outerjoin(HostAccount, HostAccount.user_id == Payout.host_id)
        .order_by(Payout.release_after.desc(), Payout.id)
        .limit(200)
    )
    found = rows.all()
    ceiling = await settings.get_int(session, "auto_payout_max_paise")
    seen = await attendance(session, [party.id for _, party, _, _ in found])
    return [
        AdminPayout(
            id=p.id,
            party_id=party.id,
            party_title=party.title,
            party_status=party.status,
            host=host,
            amount_paise=p.amount_paise,
            status=p.status,
            release_after=p.release_after,
            released_at=p.released_at,
            paid_at=p.paid_at,
            payment_reference=p.payment_reference,
            upi=upi if p.status not in (PayoutStatus.held, PayoutStatus.paused) else None,
            attended=seen.get(party.id, 0),
            tds_paise=p.tds_paise,
            attempts=p.attempts,
            last_error=p.last_error,
            next_attempt_at=p.next_attempt_at,
            needs_approval=p.amount_paise > ceiling
            and p.approved_at is None
            and p.status in (PayoutStatus.released, PayoutStatus.failed),
        )  # fmt: skip
        for p, party, host, upi in found
    ]


async def payouts_to_send(session: AsyncSession, admin_id: uuid.UUID) -> str:
    """A CSV of everything released and not yet paid, to transfer from the bank or a UPI app.
    It holds payout accounts, so only admins can ask, and every export is audited. In automatic
    mode it lists only failed payouts the job has given up on: anything else the job may still
    send, and paying it by hand as well would pay the host twice."""
    if await settings.get_payout_mode(session) == "auto":
        mine = and_(Payout.status == PayoutStatus.failed, Payout.next_attempt_at.is_(None))
    else:
        mine = Payout.status.in_([PayoutStatus.released, PayoutStatus.failed])
    rows = (
        await session.execute(
            select(Payout, Party.title, Profile.full_name, HostAccount.payout_handle)
            .join(Party, Party.id == Payout.party_id)
            .join(Profile, Profile.user_id == Payout.host_id)
            .outerjoin(HostAccount, HostAccount.user_id == Payout.host_id)
            .where(
                mine,
                Payout.amount_paise > 0,
            )
            .order_by(Payout.release_after, Payout.id)
        )
    ).all()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["payout_id", "host_name", "upi_id", "amount_rupees", "tds_rupees", "party", "released_at"]
    )
    for payout, title, name, upi in rows:
        writer.writerow(
            [
                payout.id,
                _safe(name),
                _safe(upi or ""),
                f"{(payout.amount_paise - payout.tds_paise) / 100:.2f}",  # what to send
                f"{payout.tds_paise / 100:.2f}",  # kept back; not sent
                _safe(title),
                payout.released_at.isoformat() if payout.released_at else "",
            ]
        )
    await write_audit(
        session, admin_id, "payouts.export", "payouts", "csv",
        {"rows": len(rows), "paise": sum(p.amount_paise for p, *_ in rows)},
    )  # fmt: skip
    return out.getvalue()


def _safe(value: str) -> str:
    """Spreadsheets run text that starts with = + - @ as a formula: defuse names and titles."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


async def notify_paid(session: AsyncSession, payout: Payout, reference: str) -> None:
    """Tell the host their money was sent (by hand or by the transfer job)."""
    party = await session.get(Party, payout.party_id)
    if party is None:
        return
    await send_notification(
        session,
        payout.host_id,
        NotificationKind.payout_paid,
        {
            "title": party.title,
            "amount": f"₹{(payout.amount_paise - payout.tds_paise) / 100:,.2f}",
            "reference": reference,
        },
    )


async def mark_paid(
    session: AsyncSession, admin_id: uuid.UUID, items: list[tuple[uuid.UUID, str]]
) -> tuple[int, int]:
    """Record that released payouts were transferred, with the bank reference of each. Only a
    `released` (or `failed`) payout can become `paid`, once; the conditional update makes a
    repeat a no-op."""
    paid = skipped = 0
    now = clock.utcnow()
    for payout_id, reference in items:
        flipped = await session.execute(
            update(Payout)
            .where(
                Payout.id == payout_id,
                # a failed transfer can be paid by hand; one being sent (processing) cannot
                Payout.status.in_([PayoutStatus.released, PayoutStatus.failed]),
                Payout.amount_paise > 0,
            )
            .values(
                status=PayoutStatus.paid, paid_at=now, payment_reference=reference, paid_by=admin_id
            )
        )
        if not flipped.rowcount:  # type: ignore[attr-defined]
            skipped += 1
            continue
        paid += 1
        payout = await session.get(Payout, payout_id)
        if payout:
            await notify_paid(session, payout, reference)
        await write_audit(
            session, admin_id, "payout.paid", "payout", payout_id, {"reference": reference}
        )
    return paid, skipped
