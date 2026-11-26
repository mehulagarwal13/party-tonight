import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CheckInIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)  # the text inside the guest's QR code


class CheckInOut(BaseModel):
    """What the host sees after a successful scan: enough to look at the person, nothing private."""

    booking_id: uuid.UUID
    guest_first_name: str
    guest_photo_url: str | None
    quantity: int
    tier_name: str
    checked_in_at: datetime
