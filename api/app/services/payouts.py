"""What each host earns, and when it is released. OWNER: platform dev (dev-a), S11.

One calculation (`party_money`) feeds both the host dashboard and the payout job, so the number
a host sees is the number they are paid.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.dispute import Dispute
from app.models.enums import (
    BookingStatus,
    DisputeStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    ProfileStatus,
    RefundStatus,
)
from app.models.host_account import HostAccount
from app.models.party import Party
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.refund import Refund
from app.services import disputes, settings
from app.services.host_trust import (
    PARTIES_TO_TRUST,
    PAYOUT_DELAY_NEW,
    PAYOUT_DELAY_TRUSTED,
    PAYOUT_HANDLE_COOLDOWN,
    attended_seats,
    qualifying_parties,
)
from app.services.pricing import host_net
from app.services.reviews import has_open_report

KEPT = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)
PAID = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)


@dataclass
class Money:
    seats: int = 0  # seats the host actually sold
    gross_paise: int = 0  # ticket money the host keeps (platform fee is never the host's)
    net_paise: int = 0  # that, minus our commission, plus what we top up for our own discounts
    topup_paise: int = 0  # the part of net that is our money (platform discounts)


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
    lost = select(Dispute.booking_id).where(Dispute.status == DisputeStatus.lost)
    rows = await session.execute(
        select(
            Booking.party_id,
            Booking.status,
            Booking.quantity,
            Booking.amount_paise,
            Booking.commission_bps,
            func.coalesce(refunded.c.back, 0),
            Booking.platform_credit_paise,
        )  # fmt: skip
        .outerjoin(refunded, refunded.c.bid == Booking.id)
        .where(
            Booking.party_id.in_(party_ids),
            (Booking.status.in_(KEPT))
            | ((Booking.status == BookingStatus.cancelled_by_guest) & Booking.id.in_(paid)),
            ~Booking.id.in_(lost),  # the bank took this money back: the host is not paid for it
        )
    )
    out: dict[uuid.UUID, Money] = {}
    for party_id, status, quantity, amount, bps, back, topup in rows.all():
        kept = max(0, amount - int(back))
        m = out.setdefault(party_id, Money())
        m.seats += quantity if status in KEPT else 0
        m.gross_paise += kept
        m.net_paise += host_net(kept, bps)
        if status in KEPT:  # a discount we funded is paid to the host by us, on top
            m.net_paise += topup
            m.topup_paise += topup
    return out


async def party_remaining(
    session: AsyncSession, party_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """The money still in our account for each party: what its guests paid, minus refunds and
    chargebacks we lost. Of this, the host's share is paid out and the rest is our revenue."""
    if not party_ids:
        return {}
    back = (
        select(Refund.payment_id.label("pid"), func.sum(Refund.amount_paise).label("n"))
        .where(Refund.status == RefundStatus.processed)
        .group_by(Refund.payment_id)
        .subquery()
    )
    taken = (
        select(Dispute.payment_id.label("pid"), func.sum(Dispute.amount_paise).label("n"))
        .where(Dispute.status == DisputeStatus.lost)
        .group_by(Dispute.payment_id)
        .subquery()
    )
    rows = await session.execute(
        select(
            Booking.party_id,
            Payment.amount_paise,
            func.coalesce(back.c.n, 0),
            func.coalesce(taken.c.n, 0),
        )  # fmt: skip
        .join(Booking, Booking.id == Payment.booking_id)
        .outerjoin(back, back.c.pid == Payment.id)
        .outerjoin(taken, taken.c.pid == Payment.id)
        .where(Booking.party_id.in_(party_ids), Payment.status.in_(PAID))
    )
    out: dict[uuid.UUID, int] = {}
    for party_id, amount, refunded, lost in rows.all():
        out[party_id] = out.get(party_id, 0) + max(0, amount - int(refunded) - int(lost))
    return out


def tds_paise(amount_paise: int, tds_bps: int) -> int:
    """Section 194-O tax kept back from a payout: half-up, in integer paise."""
    return (amount_paise * tds_bps + 5000) // 10000


def release_terms(m: Money | None, remaining: int, tds_bps: int) -> dict[str, int]:
    """The numbers fixed at the moment a payout is released, so the ledger, the CSV and the host's
    statement can never drift apart afterwards."""
    amount = m.net_paise if m else 0
    topup = m.topup_paise if m else 0
    return {
        "amount_paise": amount,
        "topup_paise": topup,
        "revenue_paise": max(0, remaining - (amount - topup)),
        "tds_paise": tds_paise(amount, tds_bps),
    }


async def _upsert(
    session: AsyncSession,
    party: Party,
    amount: int,
    status: PayoutStatus,
    now: datetime,
    due: datetime,
    terms: dict[str, int] | None = None,
) -> Payout:
    payout = await session.scalar(select(Payout).where(Payout.party_id == party.id))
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
        payout.amount_paise, payout.status, payout.release_after = amount, status, due
    if status == PayoutStatus.released:
        payout.released_at = now
        for key, value in (terms or {}).items():
            setattr(payout, key, value)
    return payout


async def release_due_payouts(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Pay out parties whose hold has passed. Money moves only when all of these are true:
    the hold is over (a day for trusted hosts, three for new ones), nobody has an open report, and
    at least one guest was really checked in at the door. No evidence of a party means the money
    stays `held` for an admin to look at. Safe to run any number of times: a released payout is
    never touched again."""
    parties = (
        await session.scalars(
            select(Party).where(
                Party.status == PartyStatus.completed,
                Party.end_at <= now - PAYOUT_DELAY_TRUSTED,
                ~select(Payout.id)
                .where(
                    Payout.party_id == Party.id,
                    # held and paused are looked at again; anything released, in flight,
                    # failed or paid belongs to the transfer job and an admin now.
                    Payout.status.notin_([PayoutStatus.held, PayoutStatus.paused]),
                )
                .exists(),
            )
        )
    ).all()
    ids = [p.id for p in parties]
    money = await party_money(session, ids)
    remaining = await party_remaining(session, ids)
    tds_bps = await settings.get_int(session, "tds_bps")
    qualifying = await qualifying_parties(session, list({p.host_id for p in parties}))
    seats_came = await attended_seats(session, ids)
    suspended = set(
        (
            await session.scalars(
                select(Profile.user_id).where(
                    Profile.user_id.in_({p.host_id for p in parties}),
                    Profile.status == ProfileStatus.suspended,
                )
            )
        ).all()
    )
    changed = dict(
        (
            await session.execute(
                select(HostAccount.user_id, HostAccount.payout_handle_changed_at).where(
                    HostAccount.user_id.in_({p.host_id for p in parties}),
                    HostAccount.payout_handle_changed_at.is_not(None),
                )
            )
        ).all()
    )
    released = paused = held = 0
    for party in parties:
        assert party.end_at is not None
        # trust counts the OTHER parties only: this one cannot vouch for its own payout
        others = qualifying.get(party.host_id, set()) - {party.id}
        trusted = len(others) >= PARTIES_TO_TRUST
        delay = PAYOUT_DELAY_TRUSTED if trusted else PAYOUT_DELAY_NEW
        due = party.end_at + delay
        if now < due:
            continue
        switched = changed.get(party.host_id)
        if switched is not None and now < switched + PAYOUT_HANDLE_COOLDOWN:
            continue  # payout account just changed: wait, in case the account was taken over
        m = money.get(party.id)
        left = remaining.get(party.id, 0)
        terms = release_terms(m, left, tds_bps)
        if m is None or (m.gross_paise == 0 and m.net_paise == 0):
            # Nothing to pay the host (free party, or every ticket was refunded). Close any stale
            # row; money we still hold (a platform fee that is never refunded) becomes revenue.
            stale = await session.scalar(select(Payout).where(Payout.party_id == party.id))
            if stale is not None or left > 0:
                await _upsert(session, party, 0, PayoutStatus.released, now, due, terms)
            continue
        if (
            party.host_id in suspended
            or await has_open_report(session, party.id)
            or await disputes.has_open_dispute(session, party.id)
        ):
            await _upsert(session, party, m.net_paise, PayoutStatus.paused, now, due)
            paused += 1
        elif seats_came.get(party.id, 0) < max(1, -(-m.seats * 5 // 10)):  # under half came
            await _upsert(session, party, m.net_paise, PayoutStatus.held, now, due)
            held += 1
        else:
            await _upsert(session, party, m.net_paise, PayoutStatus.released, now, due, terms)
            released += 1
    await session.flush()
    return {"released": released, "paused": paused, "held": held}
