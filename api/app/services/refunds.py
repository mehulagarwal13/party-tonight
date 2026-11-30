"""Refunds. OWNER: platform dev (dev-a), S9. Nobody else talks to the payment gateway about refunds.

Rules (the product plan's refund table):
- Guest cancels: a share of the TICKET by policy and how far ahead the party is; the platform fee is
  never refunded. Host cancels, or an admin refunds: everything (ticket and fee).
- Every function runs in the caller's transaction and only flushes; the caller commits.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.payments import PaymentGateway, get_gateway
from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    CancellationPolicy,
    PaymentStatus,
    RefundReason,
    RefundStatus,
)
from app.models.party import Party
from app.models.payment import Payment
from app.models.refund import Refund

Actor = Literal["guest", "host", "admin"]
_ACTOR: dict[RefundReason, Actor] = {
    RefundReason.guest_cancel: "guest",
    RefundReason.host_cancel: "host",
    RefundReason.admin: "admin",
    RefundReason.duplicate: "admin",
}

# Percent of the ticket refunded when the guest cancels: 72 h or more ahead, 24 to 72 h, under 24 h.
GUEST_PERCENT: dict[CancellationPolicy, tuple[int, int, int]] = {
    CancellationPolicy.flexible: (100, 100, 50),
    CancellationPolicy.moderate: (100, 50, 0),
    CancellationPolicy.strict: (50, 0, 0),
}


@dataclass(frozen=True)
class RefundPreview:
    ticket_refund_paise: int
    fee_refund_paise: int
    percent: int  # of the ticket

    @property
    def total_paise(self) -> int:
        return self.ticket_refund_paise + self.fee_refund_paise


@dataclass(frozen=True)
class RefundResult:
    refund_id: uuid.UUID
    amount_paise: int
    status: Literal["pending", "processed", "failed"]


def compute_refund(
    *,
    policy: CancellationPolicy,
    start_at: datetime,
    now: datetime,
    actor: Actor,
    ticket_paise: int,
    fee_paise: int,
    transferred: bool = False,
) -> RefundPreview:
    """The whole refund table as one pure function (no database, easy to test exhaustively)."""
    if actor in ("host", "admin"):
        return RefundPreview(ticket_paise, fee_paise, 100)
    if (
        transferred
    ):  # a gift: the refund would go to whoever paid, so the new owner cannot cancel for money
        return RefundPreview(0, 0, 0)
    ahead = start_at - now
    if ahead >= timedelta(hours=72):  # exactly 72 h counts as the better window
        percent = GUEST_PERCENT[policy][0]
    elif ahead >= timedelta(hours=24):
        percent = GUEST_PERCENT[policy][1]
    elif ahead > timedelta(0):
        percent = GUEST_PERCENT[policy][2]
    else:  # the party has started
        percent = 0
    return RefundPreview((ticket_paise * percent + 50) // 100, 0, percent)  # half-up, in paise


async def _load(session: AsyncSession, booking_id: uuid.UUID) -> tuple[Booking, Party]:
    row = (
        await session.execute(
            select(Booking, Party)
            .join(Party, Party.id == Booking.party_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Booking not found.")
    return row[0], row[1]


async def _paid(
    session: AsyncSession, booking_id: uuid.UUID, *, include_refunded: bool = False
) -> Payment | None:
    """The booking's captured payment; `include_refunded` also finds a fully refunded one."""
    statuses = [PaymentStatus.captured, PaymentStatus.partially_refunded]
    if include_refunded:
        statuses.append(PaymentStatus.refunded)
    # The genuine payment first (captured, then part-refunded, then refunded), oldest first, so a
    # refunded duplicate charge can never be mistaken for the real one.
    rank = case(
        (Payment.status == PaymentStatus.captured, 0),
        (Payment.status == PaymentStatus.partially_refunded, 1),
        else_=2,
    )
    return await session.scalar(
        select(Payment)
        .where(Payment.booking_id == booking_id, Payment.status.in_(statuses))
        .order_by(rank, Payment.created_at, Payment.id)
        .limit(1)
    )


async def refund_preview(
    session: AsyncSession, booking_id: uuid.UUID, actor: Actor = "guest"
) -> RefundPreview:
    """What cancelling now would give back (shown to the guest before they confirm)."""
    booking, party = await _load(session, booking_id)
    if await _paid(session, booking_id) is None or party.start_at is None:
        return RefundPreview(0, 0, 0)  # nothing was paid, so nothing comes back
    return compute_refund(
        policy=party.cancellation_policy, start_at=party.start_at, now=clock.utcnow(), actor=actor,
        ticket_paise=booking.amount_paise, fee_paise=booking.fee_paise,
        transferred=booking.transferred_at is not None,
    )  # fmt: skip


def _result(refund: Refund) -> RefundResult:
    return RefundResult(refund.id, refund.amount_paise, refund.status.value)  # type: ignore[arg-type]


async def refund_booking(
    session: AsyncSession,
    booking_id: uuid.UUID,
    reason: RefundReason,
    gateway: PaymentGateway | None = None,
) -> RefundResult:
    """Refund a paid booking. Idempotent per (booking, reason): a repeat returns the same refund.

    Raises 409 `not_paid` if there is nothing to refund and 502 `refund_failed` if the gateway
    refuses (so the caller's whole transaction, for example a cancellation, rolls back).
    """
    done = await session.scalar(
        select(Refund).where(Refund.booking_id == booking_id, Refund.reason == reason)
    )
    if done is not None:
        return _result(done)
    booking, party = await _load(session, booking_id)
    payment = await _paid(session, booking_id, include_refunded=True)
    if payment is None or party.start_at is None:
        raise ApiError(409, "not_paid", "There is no payment to refund for this booking.")

    wanted = compute_refund(
        policy=party.cancellation_policy, start_at=party.start_at, now=clock.utcnow(),
        actor=_ACTOR[reason], ticket_paise=booking.amount_paise, fee_paise=booking.fee_paise,
        transferred=booking.transferred_at is not None,
    )  # fmt: skip
    already = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(
                    Refund.payment_id == payment.id
                )
            )
        ).scalar_one()
    )
    amount = max(
        0, min(wanted.total_paise, payment.amount_paise - already)
    )  # never more than was paid
    ticket = min(wanted.ticket_refund_paise, amount)
    refund = Refund(
        booking_id=booking_id, payment_id=payment.id, reason=reason, ticket_paise=ticket,
        fee_paise=amount - ticket, amount_paise=amount, status=RefundStatus.pending,
    )  # fmt: skip
    try:
        async with (
            session.begin_nested()
        ):  # a parallel call that got here first wins the unique key
            session.add(refund)
    except IntegrityError:
        existing = await session.scalar(
            select(Refund).where(Refund.booking_id == booking_id, Refund.reason == reason)
        )
        assert existing is not None
        return _result(existing)

    if amount == 0:
        refund.status = RefundStatus.processed  # a policy that gives nothing back is still recorded
    else:
        assert payment.gateway_payment_id is not None
        out = await (gateway or get_gateway()).refund(
            payment_id=payment.gateway_payment_id, amount_paise=amount,
            idempotency_key=f"{booking_id}:{reason.value}",
        )  # fmt: skip
        if out.status != "processed":
            raise ApiError(
                502, "refund_failed", "The refund could not be completed. Please try again."
            )
        refund.status, refund.gateway_ref = RefundStatus.processed, out.refund_id
    if already + amount > 0:  # a refund of nothing leaves the payment as it was
        full = already + amount >= payment.amount_paise
        payment.status = PaymentStatus.refunded if full else PaymentStatus.partially_refunded
    await session.flush()
    return _result(refund)


async def refund_all_for_party(
    session: AsyncSession, party_id: uuid.UUID, gateway: PaymentGateway | None = None
) -> list[RefundResult]:
    """Admin tool: refund every paid booking of a party in full. Safe to run twice."""
    ids = (
        await session.scalars(
            select(Booking.id)
            .join(Payment, Payment.booking_id == Booking.id)
            .where(
                Booking.party_id == party_id,
                Booking.status.in_(
                    [BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed]
                ),
                Payment.status.in_([PaymentStatus.captured, PaymentStatus.partially_refunded]),
            )
            .distinct()
        )
    ).all()
    return [await refund_booking(session, i, RefundReason.admin, gateway) for i in ids]


async def refund_duplicate_payment(
    session: AsyncSession, payment: Payment, gateway: PaymentGateway | None = None
) -> RefundResult:
    """A second charge for a booking that is already paid: give all of it back.

    It is recorded as the fee part, so the host's ticket money is untouched. Each refund needs a
    free (booking, reason) slot, so the first unused reason is taken."""
    taken = set(
        (
            await session.scalars(
                select(Refund.reason).where(Refund.booking_id == payment.booking_id)
            )
        ).all()
    )
    reason = next(
        (
            r
            for r in (
                RefundReason.duplicate,
                RefundReason.admin,
                RefundReason.host_cancel,
                RefundReason.guest_cancel,
            )
            if r not in taken
        ),
        None,
    )
    if reason is None or payment.gateway_payment_id is None:
        raise ApiError(502, "refund_failed", "The duplicate payment could not be refunded.")
    refund = Refund(
        booking_id=payment.booking_id, payment_id=payment.id, reason=reason, ticket_paise=0,
        fee_paise=payment.amount_paise, amount_paise=payment.amount_paise,
        status=RefundStatus.pending,
    )  # fmt: skip
    session.add(refund)
    await session.flush()
    out = await (gateway or get_gateway()).refund(
        payment_id=payment.gateway_payment_id, amount_paise=payment.amount_paise,
        idempotency_key=f"duplicate:{payment.id}",
    )  # fmt: skip
    if out.status != "processed":
        raise ApiError(502, "refund_failed", "The duplicate payment could not be refunded.")
    refund.status, refund.gateway_ref = RefundStatus.processed, out.refund_id
    payment.status = PaymentStatus.refunded
    await session.flush()
    return _result(refund)
