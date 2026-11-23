from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

RefundReason = Literal["guest_cancel", "host_cancel", "admin"]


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
    STUB (C16 makes it real).
    """
    raise NotImplementedError("refund_booking lands in C16")
