"""Payments. OWNER: platform dev (dev-a). Built in S4 (see docs/DEV-A-PLATFORM-PLAN.md).

STUB: the signature is the contract the guest-side dev's checkout calls.
Payment is confirmed ONLY by the signed webhook (handle_event), never by the frontend.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking


@dataclass(frozen=True)
class PaymentOrder:
    order_id: str
    amount_paise: int  # ticket + platform fee, as computed by pricing.quote


async def start_payment(session: AsyncSession, booking: Booking) -> PaymentOrder:
    """Create the payments row and a gateway order for a pending_payment booking."""
    raise NotImplementedError("dev-a, S4")
