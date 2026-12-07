import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import (
    AlcoholPolicy,
    BookingMode,
    CancellationPolicy,
    FoodOption,
    PartyStatus,
    PartyType,
    VenueType,
)


class HostCard(BaseModel):
    username: str
    first_name: str
    photo_url: str | None
    rating_avg: float
    rating_count: int
    verified: bool = False  # identity checked by our team
    member_since: int | None = None  # year
    superhost: bool = False


class FeedItem(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    cover_url: str | None
    photos: list[str] = []  # the first few photos in order (cover first), for swiping on the card
    area_label: str | None
    start_at: datetime
    end_at: datetime
    vibe_tags: list[str]
    price_from_paise: int
    seats_left: int
    capacity: int
    sold_out: bool
    min_age: int
    alcohol_policy: AlcoholPolicy
    host: HostCard
    distance_km: int | None = None  # only when the visitor searched near a point


class FeedPage(BaseModel):
    items: list[FeedItem]
    next_cursor: str | None


class TierPublic(BaseModel):
    id: uuid.UUID
    name: str
    price_paise: int
    seats_left: int
    on_sale: bool  # false once the tier's sale window has ended
    sale_ends_at: datetime | None = None  # an early-bird price shows when it stops


class PartyPublic(BaseModel):
    """What anyone may see about a listing. Never the address, coordinates or the host's contact."""

    id: uuid.UUID
    slug: str
    status: PartyStatus
    title: str
    type: PartyType | None
    description: str
    vibe_tags: list[str]
    venue_type: VenueType | None
    start_at: datetime
    end_at: datetime
    capacity: int
    min_age: int
    alcohol_policy: AlcoholPolicy
    food: FoodOption
    dress_code: str | None
    rules: list[str]
    booking_mode: BookingMode
    cancellation_policy: CancellationPolicy
    area_label: str | None
    playlist_url: str | None
    photos: list[str]
    tiers: list[TierPublic]
    seats_left: int
    sold_out: bool
    host: HostCard
