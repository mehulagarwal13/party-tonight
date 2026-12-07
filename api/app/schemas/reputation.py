import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import ReviewRole


class ReviewItem(BaseModel):
    id: uuid.UUID
    stars: int
    text: str
    created_at: datetime
    role: ReviewRole
    author_first_name: str
    author_photo_url: str | None
    party_title: str | None  # only on reviews of a host: a guest's would list where they went


class ReviewsOut(BaseModel):
    items: list[ReviewItem]
    next_cursor: str | None


class GuestStats(BaseModel):
    """What a host may know about a guest: a track record, never contact details."""

    attended: int  # parties they were checked in at
    missed: int  # paid parties where nobody checked them in (the host may simply not have scanned)
    rating_avg: float
    rating_count: int
    verified: bool
    member_since: int | None
