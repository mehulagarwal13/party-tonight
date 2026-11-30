import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import BookingStatus
from app.schemas.reputation import GuestStats


class GuestRow(BaseModel):
    """One booking as the host sees it: enough to recognise a person, never to contact them."""

    booking_id: uuid.UUID
    first_name: str
    photo_url: str | None
    age_range: str
    quantity: int
    companions: list[str] = []
    status: BookingStatus
    tier_name: str
    request_note: str | None
    checked_in_at: datetime | None
    stats: GuestStats | None = None  # their track record, so a host can decide on a request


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
