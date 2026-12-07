"""Payments. OWNER: platform dev (dev-a). See docs/DEV-A-PLATFORM-PLAN.md (P1).

Payment is confirmed ONLY by the signed webhook (handle_event), never by the frontend.
Functions run in the caller's transaction and only flush(); the caller commits.
"""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.payments import GatewayEvent, PaymentGateway, get_gateway
from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, PaymentStatus, RefundReason
from app.models.party import Party
from app.models.payment import Payment, WebhookEvent
from app.services import disputes
from app.services.bookings import confirm_booking
from app.services.refunds import refund_booking, refund_duplicate_payment

GATEWAY_NAME = "mock"


@dataclass(frozen=True)
class PaymentOrder:
    order_id: str
    amount_paise: int  # ticket + platform fee, as stored on the booking


async def _open_order(session: AsyncSession, booking: Booking) -> Payment | None:
    return await session.scalar(
        select(Payment).where(
            Payment.booking_id == booking.id, Payment.status == PaymentStatus.created
        )
    )


async def start_payment(
    session: AsyncSession, booking: Booking, gateway: PaymentGateway | None = None
) -> PaymentOrder:
    """Create the payments row and a gateway order for a pending_payment booking.

    Idempotent: while an order is still open, every call returns that same order.
    After a failed payment the guest may retry, which opens a new order.
    """
    if booking.status != BookingStatus.pending_payment:
        raise ApiError(409, "not_payable", "This booking is not waiting for payment.")
    if booking.hold_expires_at is None or booking.hold_expires_at <= clock.utcnow():
        raise ApiError(409, "booking_expired", "Your hold has expired. Please book again.")
    party = await session.get(Party, booking.party_id)
    if party is None or party.status in (
        PartyStatus.cancelled,
        PartyStatus.completed,
        PartyStatus.rejected,
    ):
        raise ApiError(409, "party_closed", "This party is no longer taking bookings.")
    amount = booking.amount_paise + booking.fee_paise
    if amount <= 0:
        raise ApiError(409, "nothing_to_pay", "This booking is free.")
    if await session.scalar(
        select(Payment.id).where(
            Payment.booking_id == booking.id, Payment.status == PaymentStatus.captured
        )
    ):
        raise ApiError(409, "already_paid", "This booking is already paid.")

    existing = await _open_order(session, booking)
    if existing is None:
        order = await (gateway or get_gateway()).create_order(
            booking_id=booking.id, amount_paise=amount
        )
        try:
            # Savepoint: if a parallel call won the race, only this insert is undone.
            async with session.begin_nested():
                session.add(
                    Payment(
                        booking_id=booking.id,
                        gateway=GATEWAY_NAME,
                        gateway_order_id=order.order_id,
                        amount_paise=amount,
                    )
                )
        except IntegrityError:  # uq_payments_one_open_per_booking
            existing = await _open_order(session, booking)
            assert existing is not None
            return PaymentOrder(existing.gateway_order_id, existing.amount_paise)
        return PaymentOrder(order.order_id, amount)
    return PaymentOrder(existing.gateway_order_id, existing.amount_paise)


HandleResult = Literal["processed", "duplicate"]


async def _record_event(session: AsyncSession, event: GatewayEvent) -> bool:
    """Insert the event; False means we have seen it before (a replay)."""
    try:
        async with session.begin_nested():  # a replay undoes only this insert
            session.add(WebhookEvent(provider=GATEWAY_NAME, event_id=event.event_id))
    except IntegrityError:
        return False
    return True


async def handle_event(session: AsyncSession, event: GatewayEvent) -> HandleResult:
    """Apply a gateway event whose signature the caller already verified.

    The only place a payment becomes captured. A replayed event changes nothing.
    Raises ApiError (the whole transaction rolls back, the event is not recorded) when
    the event does not match what we expect.
    """
    if not await _record_event(session, event):
        return "duplicate"

    if event.type.startswith("dispute."):  # a chargeback, found by payment (it has no order)
        await disputes.record_from_gateway(session, event)
        return "processed"

    payment = await session.scalar(
        select(Payment).where(Payment.gateway_order_id == event.order_id)
    )
    if payment is None:
        raise ApiError(400, "unknown_order", "No payment exists for this order.")

    if event.type == "payment.captured":
        await _on_captured(session, payment, event)
    elif event.type == "payment.failed":
        if payment.status == PaymentStatus.created:  # never downgrade a captured payment
            payment.status = PaymentStatus.failed
    # refund.processed: nothing to do, our refund rows are written by refund_booking.
    await session.flush()
    return "processed"


async def _on_captured(session: AsyncSession, payment: Payment, event: GatewayEvent) -> None:
    if event.amount_paise != payment.amount_paise:
        raise ApiError(400, "amount_mismatch", "Paid amount does not match the order.")
    if payment.status not in (PaymentStatus.created, PaymentStatus.failed):
        return  # already captured (a second capture event): nothing more to do
    # A real gateway can report "failed" for one attempt and "captured" for a later one on the
    # same order, so a failed order can still be paid. The money is real: never drop it.
    payment.status = PaymentStatus.captured
    payment.gateway_payment_id = event.payment_id
    await session.flush()
    paid_twice = await session.scalar(
        select(Payment.id).where(
            Payment.booking_id == payment.booking_id,
            Payment.id != payment.id,
            # a refunded one counts: the booking was paid once already, so this is a second charge
            Payment.status.in_(
                [PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded]
            ),
        )
    )
    if paid_twice is not None:  # a second charge for a booking that is already paid
        await refund_duplicate_payment(session, payment)
        return
    try:
        async with session.begin_nested():  # a refused confirm undoes only its own changes
            await confirm_booking(session, payment.booking_id)
    except ApiError as e:
        if e.status_code != 409:
            raise
        # The money arrived but the booking can no longer be confirmed (hold lapsed,
        # booking cancelled): give all of it back, ticket and fee.
        await refund_booking(session, payment.booking_id, RefundReason.admin)
