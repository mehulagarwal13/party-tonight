"""The numbers the team runs the business by. Read-only; the same rules as the money code
(a booking counts when it stands; a refund comes off what was paid)."""

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.booking import Booking
from app.models.email import EmailOutbox
from app.models.enums import (
    BookingStatus,
    EmailStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    RefundStatus,
    ReportStatus,
    VerificationStatus,
)
from app.models.party import Party
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.refund import Refund
from app.models.review import Report
from app.models.user import User
from app.models.verification import Verification
from app.schemas.metrics import DayPoint, Metrics, Queues, TopRow

STAND = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)
PAID = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)


async def _one(session: AsyncSession, query) -> int:  # type: ignore[no-untyped-def]
    return int((await session.execute(query)).scalar_one() or 0)


async def overview(session: AsyncSession, days: int) -> Metrics:
    now = clock.utcnow()
    since = now - timedelta(days=days)

    gmv = await _one(
        session,
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
            Payment.status.in_(PAID), Payment.created_at >= since
        ),
    )
    refunded = await _one(
        session,
        select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(
            Refund.status == RefundStatus.processed, Refund.created_at >= since
        ),
    )
    standing = (Booking.status.in_(STAND), Booking.created_at >= since)
    bookings = await _one(session, select(func.count()).where(*standing))
    seats = await _one(
        session, select(func.coalesce(func.sum(Booking.quantity), 0)).where(*standing)
    )
    revenue_rows = (
        await session.execute(
            select(Booking.fee_paise, Booking.amount_paise, Booking.commission_bps).where(*standing)
        )
    ).all()
    revenue = sum(fee + (amount * bps + 5000) // 10_000 for fee, amount, bps in revenue_rows)

    series: dict[date, list[int]] = {
        (since + timedelta(days=i + 1)).date(): [0, 0] for i in range(days)
    }
    for created, amount in (
        await session.execute(
            select(Payment.created_at, Payment.amount_paise).where(
                Payment.status.in_(PAID), Payment.created_at >= since
            )
        )
    ).all():
        if created.date() in series:
            series[created.date()][0] += amount
    for (created,) in (await session.execute(select(Booking.created_at).where(*standing))).all():
        if created.date() in series:
            series[created.date()][1] += 1

    top_hosts = [
        TopRow(id=hid, name=name, sales_paise=int(total or 0), seats=int(qty or 0))
        for hid, name, total, qty in (
            await session.execute(
                select(
                    Party.host_id,
                    Profile.username,
                    func.sum(Booking.amount_paise),
                    func.sum(Booking.quantity),
                )
                .join(Party, Party.id == Booking.party_id)
                .join(Profile, Profile.user_id == Party.host_id)
                .where(*standing)
                .group_by(Party.host_id, Profile.username)
                .order_by(func.sum(Booking.amount_paise).desc())
                .limit(5)
            )
        ).all()
    ]
    top_parties = [
        TopRow(id=pid, name=title, sales_paise=int(total or 0), seats=int(qty or 0))
        for pid, title, total, qty in (
            await session.execute(
                select(
                    Party.id,
                    Party.title,
                    func.sum(Booking.amount_paise),
                    func.sum(Booking.quantity),
                )
                .join(Party, Party.id == Booking.party_id)
                .where(*standing)
                .group_by(Party.id, Party.title)
                .order_by(func.sum(Booking.amount_paise).desc())
                .limit(5)
            )
        ).all()
    ]

    to_send = (
        await session.execute(
            select(func.count(), func.coalesce(func.sum(Payout.amount_paise), 0)).where(
                Payout.status == PayoutStatus.released, Payout.amount_paise > 0
            )
        )
    ).one()
    queues = Queues(
        listings_in_review=await _one(
            session, select(func.count()).where(Party.status == PartyStatus.in_review)
        ),
        verifications_waiting=await _one(
            session, select(func.count()).where(Verification.status == VerificationStatus.pending)
        ),
        open_reports=await _one(
            session, select(func.count()).where(Report.status == ReportStatus.open)
        ),
        urgent_reports=await _one(
            session,
            select(func.count()).where(Report.status == ReportStatus.open, Report.urgent.is_(True)),
        ),
        held_payouts=await _one(
            session, select(func.count()).where(Payout.status == PayoutStatus.held)
        ),
        payouts_to_send=int(to_send[0]),
        payouts_to_send_paise=int(to_send[1]),
        emails_failing=await _one(
            session,
            select(func.count()).where(
                (EmailOutbox.status == EmailStatus.failed)
                | ((EmailOutbox.status == EmailStatus.pending) & (EmailOutbox.attempts > 0))
            ),
        ),
    )
    return Metrics(
        days=days,
        gmv_paise=gmv,
        refunded_paise=refunded,
        net_paise=gmv - refunded,
        refund_rate_percent=round(refunded * 100 / gmv, 1) if gmv else 0.0,
        platform_revenue_paise=revenue,
        bookings=bookings,
        seats=seats,
        new_users=await _one(session, select(func.count()).where(User.created_at >= since)),
        new_hosts=await _one(
            session,
            select(func.count()).where(Profile.is_host.is_(True), Profile.created_at >= since),
        ),
        verified_people=await _one(
            session,
            select(func.count()).where(
                Verification.status == VerificationStatus.verified,
                Verification.reviewed_at >= since,
            ),
        ),
        live_parties=await _one(
            session,
            select(func.count()).where(Party.status == PartyStatus.live, Party.end_at > now),
        ),
        parties_completed=await _one(
            session,
            select(func.count()).where(
                Party.status == PartyStatus.completed, Party.end_at >= since
            ),
        ),
        paid_out_paise=await _one(
            session,
            select(func.coalesce(func.sum(Payout.amount_paise), 0)).where(
                Payout.status == PayoutStatus.paid, Payout.paid_at >= since
            ),
        ),
        queues=queues,
        daily=[DayPoint(day=d, gmv_paise=v[0], bookings=v[1]) for d, v in sorted(series.items())],
        top_hosts=top_hosts,
        top_parties=top_parties,
    )
