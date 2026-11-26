"""What each host earns, and when it is released. OWNER: platform dev (dev-a), S11.

One calculation (`party_money`) feeds both the host dashboard and the payout job, so the number
a host sees is the number they are paid.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, PaymentStatus, PayoutStatus
from app.models.party import Party
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.refund import Refund
from app.services.pricing import host_net
from app.services.reviews import has_open_report

RELEASE_DELAY = timedelta(hours=24)  # money is held for a day after the party ends
KEPT = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)
PAID = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)


@dataclass
class Money:
    seats: int = 0  # seats the host actually sold
    gross_paise: int = 0  # ticket money the host keeps (platform fee is never the host's)
    net_paise: int = 0  # that, minus our commission


async def party_money(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, Money]:
    """The host's kept ticket money per party, computed from the bookings themselves.

    Counts bookings that stand, plus guests who cancelled but were only part-refunded (the host
    keeps the unrefunded part). Commission is taken per booking at the rate it was booked with.
    """
    if not party_ids:
        return {}
    refunded = (
        select(Refund.booking_id.label("bid"), func.sum(Refund.ticket_paise).label("back"))
        .group_by(Refund.booking_id)
        .subquery()
    )
    paid = select(Payment.booking_id).where(Payment.status.in_(PAID))
    rows = await session.execute(
        select(
            Booking.party_id,
            Booking.status,
            Booking.quantity,
            Booking.amount_paise,
            Booking.commission_bps,
            func.coalesce(refunded.c.back, 0),
        )  # fmt: skip
        .outerjoin(refunded, refunded.c.bid == Booking.id)
        .where(
            Booking.party_id.in_(party_ids),
            (Booking.status.in_(KEPT))
            | ((Booking.status == BookingStatus.cancelled_by_guest) & Booking.id.in_(paid)),
        )
    )
    out: dict[uuid.UUID, Money] = {}
    for party_id, status, quantity, amount, bps, back in rows.all():
        kept = max(0, amount - int(back))
        m = out.setdefault(party_id, Money())
        m.seats += quantity if status in KEPT else 0
        m.gross_paise += kept
        m.net_paise += host_net(kept, bps)
    return out


async def _upsert(
    session: AsyncSession, party: Party, amount: int, status: PayoutStatus, now: datetime
) -> Payout:
    payout = await session.scalar(select(Payout).where(Payout.party_id == party.id))
    due = party.end_at + RELEASE_DELAY if party.end_at else now
    if payout is None:
        payout = Payout(
            party_id=party.id,
            host_id=party.host_id,
            amount_paise=amount,
            status=status,
            release_after=due,
        )
        session.add(payout)
    else:
        payout.amount_paise, payout.status = amount, status
    if status == PayoutStatus.released:
        payout.released_at = now
    return payout


async def release_due_payouts(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Pay out parties that ended a day ago. An open report keeps the money held (paused) until
    it is resolved. Safe to run any number of times: a released payout is never touched again."""
    parties = (
        await session.scalars(
            select(Party).where(
                Party.status == PartyStatus.completed,
                Party.end_at <= now - RELEASE_DELAY,
                ~select(Payout.id)
                .where(Payout.party_id == Party.id, Payout.status == PayoutStatus.released)
                .exists(),
            )
        )
    ).all()
    money = await party_money(session, [p.id for p in parties])
    released = paused = 0
    for party in parties:
        m = money.get(party.id)
        if m is None or (m.gross_paise == 0 and m.net_paise == 0):
            continue  # a free party has nothing to pay
        if await has_open_report(session, party.id):
            await _upsert(session, party, m.net_paise, PayoutStatus.paused, now)
            paused += 1
        else:
            await _upsert(session, party, m.net_paise, PayoutStatus.released, now)
            released += 1
    await session.flush()
    return {"released": released, "paused": paused}
