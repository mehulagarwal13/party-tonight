import uuid
from datetime import datetime

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.party import Party, TicketTier
from app.models.user import User


async def make_booking(
    party: Party,
    guest: User,
    *,
    status: BookingStatus = BookingStatus.confirmed,
    quantity: int = 1,
    hold_expires_at: datetime | None = None,
    checked_in_at: datetime | None = None,
    commission_bps: int = 0,
) -> Booking:
    """Insert a booking directly (does NOT touch tier counters; set them yourself if you test seats)."""
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).first()
        assert tier is not None, "make_party first"
        booking = Booking(
            id=uuid.uuid4(),
            party_id=party.id,
            tier_id=tier.id,
            guest_id=guest.id,
            quantity=quantity,
            amount_paise=tier.price_paise * quantity,
            fee_paise=0,
            commission_bps=commission_bps,
            status=status,
            hold_expires_at=hold_expires_at,
            checked_in_at=checked_in_at,
        )
        s.add(booking)
        await s.commit()
        return booking
