import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CheckInIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)  # the text inside the guest's QR code


class CheckInSummary(BaseModel):
    """People (not bookings): a booking for 2 counts as 2."""

    checked_in: int
    expected: int  # confirmed plus already checked in


class CheckInOut(BaseModel):
    """What the host sees after a successful scan: enough to look at the person, nothing private."""

    booking_id: uuid.UUID
    guest_first_name: str
    guest_photo_url: str | None
    quantity: int
    companions: list[str] = []  # names the guest gave for their other seats
    tier_name: str
    checked_in_at: datetime
