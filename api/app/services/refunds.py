from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import RefundReason


@dataclass(frozen=True)
class RefundResult:
    refund_id: UUID
    amount_paise: int
    status: Literal["pending", "processed", "failed"]


async def refund_booking(
    session: AsyncSession, booking_id: UUID, reason: RefundReason
) -> RefundResult:
    """Refund a booking per its cancellation policy. Nobody else calls Razorpay refunds.

    Idempotent: unique on (booking_id, reason); a repeat call returns the existing refund.
    Runs inside the caller's transaction; the caller owns commit.
    STUB (dev-a, S9 makes it real).
    """
    raise NotImplementedError("refund_booking lands in S9 (dev-a)")


async def refund_all_for_party(session: AsyncSession, party_id: UUID) -> list[RefundResult]:
    """Full refund (ticket and platform fee) of every paid booking of a cancelled party.
    Called by the host-side cancel flow. Idempotent per booking. STUB (dev-a, S9)."""
    raise NotImplementedError("refund_all_for_party lands in S9")
