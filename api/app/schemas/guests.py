import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import BookingStatus


class GuestRow(BaseModel):
    """One booking as the host sees it: enough to recognise a person, never to contact them."""

    booking_id: uuid.UUID
    first_name: str
    photo_url: str | None
    age_range: str
    quantity: int
    status: BookingStatus
    tier_name: str
    request_note: str | None
    checked_in_at: datetime | None


class GuestCounts(BaseModel):
    requested: int
    pending_payment: int
    confirmed: int
    checked_in: int


class GuestList(BaseModel):
    counts: GuestCounts
    guests: list[GuestRow]


class DecisionOut(BaseModel):
    booking_id: uuid.UUID
    status: BookingStatus
