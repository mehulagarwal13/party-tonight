"""Booking lifecycle. OWNER: guest-side dev (dev-b). Built in S4 (see docs/DEV-B-GUEST-PLAN.md).

STUBS: signatures are the contract the host-side and platform devs code against.
Rules every real implementation must follow:
- Only this module changes `ticket_tiers.sold` and `ticket_tiers.held`.
- Holding seats is ONE atomic statement:
    UPDATE ticket_tiers SET held = held + :n WHERE id = :id AND sold + held + :n <= quantity
  (0 rows updated means sold out). Never read-then-write.
- All functions run inside the caller's transaction and only flush; the request commits.
"""

import uuid
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking

CancelledBy = Literal["guest", "host", "admin"]


async def create_booking(
    session: AsyncSession,
    guest_id: uuid.UUID,
    tier_id: uuid.UUID,
    quantity: int,
    note: str | None = None,
) -> Booking:
    """Instant mode: hold seats, status pending_payment, hold_expires_at = now + 10 min (free
    tiers confirm at once). Request mode: status requested, no seats held."""
    raise NotImplementedError("dev-b, S4")


async def approve_request(
    session: AsyncSession, booking_id: uuid.UUID, host_id: uuid.UUID
) -> Booking:
    """Host approves: holds seats, status pending_payment, hold_expires_at = now + 2 h."""
    raise NotImplementedError("dev-b, S8")


async def reject_request(
    session: AsyncSession, booking_id: uuid.UUID, host_id: uuid.UUID
) -> Booking:
    """Host rejects: status rejected."""
    raise NotImplementedError("dev-b, S8")


async def confirm_booking(session: AsyncSession, booking_id: uuid.UUID) -> Booking:
    """Called by the payment webhook after a verified capture. pending_payment -> confirmed,
    held -> sold. Idempotent: confirming a confirmed booking changes nothing."""
    raise NotImplementedError("dev-b, S4")


async def cancel_booking(session: AsyncSession, booking_id: uuid.UUID, by: CancelledBy) -> Booking:
    """Frees the seats, sets cancelled_by_guest / cancelled_by_host, calls
    refunds.refund_booking when the booking was paid, then offers the seat to the waitlist."""
    raise NotImplementedError("dev-b, S9")
