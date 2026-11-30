"""Chargebacks. While one is open the party's payout waits; an admin tracks it to the end.

Evidence is sent in the payment gateway's own dashboard (that is where the bank reads it); this
keeps the money side honest and tells the team what needs doing and by when."""

import uuid
from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.payments import GatewayEvent
from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.dispute import Dispute
from app.models.enums import DisputeStatus
from app.models.party import Party
from app.models.payment import Payment

_FROM_EVENT = {
    "dispute.open": DisputeStatus.open,
    "dispute.won": DisputeStatus.won,
    "dispute.lost": DisputeStatus.lost,
    "dispute.closed": DisputeStatus.closed,
}


async def has_open_dispute(session: AsyncSession, party_id: uuid.UUID) -> bool:
    """For the payout job: an open chargeback on any booking keeps the party's money on hold."""
    return bool(
        await session.scalar(
            select(
                exists().where(
                    Dispute.booking_id == Booking.id,
                    Booking.party_id == party_id,
                    Dispute.status == DisputeStatus.open,
                )
            )
        )
    )


async def record_from_gateway(session: AsyncSession, event: GatewayEvent) -> None:
    """A signed dispute event. The same dispute can arrive many times (opened, under review,
    lost...), so it is created once and then moved along; a final answer is never reopened."""
    payment = await session.scalar(
        select(Payment).where(Payment.gateway_payment_id == event.payment_id)
    )
    if payment is None:
        raise ApiError(400, "unknown_payment", "No payment matches this dispute.")
    status = _FROM_EVENT[event.type]  # type: ignore[index]
    row = await session.scalar(
        select(Dispute).where(Dispute.gateway_dispute_id == event.dispute_id)
    )
    if row is None:
        row = Dispute(
            booking_id=payment.booking_id, payment_id=payment.id,
            gateway_dispute_id=event.dispute_id, amount_paise=event.amount_paise,
            reason=(event.reason or "")[:200], status=status, respond_by=event.respond_by,
        )  # fmt: skip
        session.add(row)
    elif row.status == DisputeStatus.open:
        row.status = status
        row.respond_by = event.respond_by or row.respond_by
    if row.status != DisputeStatus.open and row.resolved_at is None:
        row.resolved_at = clock.utcnow()
    await session.flush()


async def log_by_hand(
    session: AsyncSession,
    booking_id: uuid.UUID,
    amount_paise: int,
    reason: str,
    respond_by: datetime | None,
) -> Dispute:
    """For a bank chargeback that did not come through the gateway."""
    payment = await session.scalar(
        select(Payment).where(Payment.booking_id == booking_id).order_by(Payment.created_at)
    )
    if payment is None:
        raise ApiError(404, "not_found", "That booking has no payment.")
    row = Dispute(
        booking_id=booking_id, payment_id=payment.id, amount_paise=amount_paise,
        reason=reason[:200], respond_by=respond_by,
    )  # fmt: skip
    try:
        async with session.begin_nested():
            session.add(row)
    except IntegrityError as exc:
        raise ApiError(409, "conflict", "Could not log this dispute.") from exc
    await session.flush()
    return row


async def resolve(
    session: AsyncSession, dispute_id: uuid.UUID, status: DisputeStatus, note: str
) -> Dispute:
    row = await session.get(Dispute, dispute_id)
    if row is None:
        raise ApiError(404, "not_found", "Dispute not found.")
    if status == DisputeStatus.open:
        raise ApiError(422, "validation_error", "Pick won, lost or closed.", {"status": "Invalid"})
    row.status, row.note, row.resolved_at = status, note[:500], clock.utcnow()
    await session.flush()
    return row


async def listing(session: AsyncSession, status: DisputeStatus | None) -> list[tuple[Dispute, str]]:
    q = (
        select(Dispute, Party.title)
        .join(Booking, Booking.id == Dispute.booking_id)
        .join(Party, Party.id == Booking.party_id)
        .order_by(Dispute.respond_by.asc().nulls_last(), Dispute.created_at.desc())
        .limit(200)
    )
    if status:
        q = q.where(Dispute.status == status)
    return [(d, title) for d, title in (await session.execute(q)).all()]
