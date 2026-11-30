import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from app.models.enums import (
    AlcoholPolicy,
    BookingMode,
    CancellationPolicy,
    FoodOption,
    GenderMode,
    PartyStatus,
    PartyType,
    VenueType,
)
from app.services.vibes import VIBES


class PartyFields(BaseModel):
    """Everything a host can set on a draft. Unset fields are left alone on PATCH."""

    title: str | None = Field(default=None, min_length=1, max_length=60)
    type: PartyType | None = None
    description: str | None = Field(default=None, max_length=1000)
    vibe_tags: list[str] | None = Field(default=None, max_length=5)
    venue_type: VenueType | None = None
    start_at: AwareDatetime | None = None
    end_at: AwareDatetime | None = None
    capacity: int | None = Field(default=None, ge=5, le=150)
    min_age: Literal[18, 21, 25] | None = None
    alcohol_policy: AlcoholPolicy | None = None
    food: FoodOption | None = None
    dress_code: str | None = Field(default=None, max_length=100)
    rules: list[str] | None = Field(default=None, max_length=10)
    booking_mode: BookingMode | None = None
    gender_mode: GenderMode | None = None
    cancellation_policy: CancellationPolicy | None = None
    area_label: str | None = Field(default=None, max_length=80)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    playlist_url: str | None = Field(default=None, max_length=300, pattern=r"^https://")
    full_address: str | None = Field(default=None, max_length=300)  # stored privately
    address_notes: str | None = Field(default=None, max_length=300)  # stored privately

    @field_validator("title")
    @classmethod
    def _title(cls, v: str | None) -> str:
        if v is None or not v.strip():
            raise ValueError("Title is required")
        return v.strip()

    @field_validator("alcohol_policy")
    @classmethod
    def _no_served_alcohol(cls, v: AlcoholPolicy | None) -> AlcoholPolicy | None:
        if v == AlcoholPolicy.served:
            raise ValueError("Served alcohol is not supported yet")
        return v

    @field_validator("vibe_tags", "rules")
    @classmethod
    def _short_items(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        clean = [i.strip() for i in v if i.strip()]
        if any(len(i) > 120 for i in clean):
            raise ValueError("Each item must be 120 characters or fewer")
        return clean

    @field_validator("vibe_tags")
    @classmethod
    def _known_vibes(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and any(t not in VIBES for t in v):
            raise ValueError("Choose vibes from the list")
        return list(dict.fromkeys(v)) if v is not None else None


class PartyCreate(PartyFields):
    title: str = Field(min_length=1, max_length=60)  # type: ignore[assignment]


class PartyPatch(PartyFields):
    pass


class TierIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    price_paise: int = Field(ge=0, le=1_000_000)  # free is allowed; max Rs 10,000
    quantity: int = Field(ge=1, le=150)
    sale_ends_at: AwareDatetime | None = None


class TierPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    price_paise: int | None = Field(default=None, ge=0, le=1_000_000)
    quantity: int | None = Field(default=None, ge=1, le=150)
    sale_ends_at: AwareDatetime | None = None


class TierOut(BaseModel):
    id: uuid.UUID
    name: str
    price_paise: int
    quantity: int
    sold: int
    held: int
    sale_ends_at: datetime | None
    has_bookings: bool = False  # true: the price cannot change and the ticket cannot be deleted


class PhotoOut(BaseModel):
    id: uuid.UUID
    url: str


class PartyOut(BaseModel):
    """The host's own view of a listing (includes the private address)."""

    id: uuid.UUID
    status: PartyStatus
    slug: str | None
    rejection_reason: str | None
    cancel_reason: str | None = None
    series_id: uuid.UUID | None = None  # set when this party is one date of a repeating series
    title: str
    type: PartyType | None
    description: str
    vibe_tags: list[str]
    venue_type: VenueType | None
    start_at: datetime | None
    end_at: datetime | None
    capacity: int | None
    min_age: int
    alcohol_policy: AlcoholPolicy
    food: FoodOption
    dress_code: str | None
    rules: list[str]
    booking_mode: BookingMode
    gender_mode: GenderMode
    cancellation_policy: CancellationPolicy
    area_label: str | None
    lat: float | None
    lng: float | None
    playlist_url: str | None
    full_address: str
    address_notes: str
    photos: list[PhotoOut]
    tiers: list[TierOut]
    locked_fields: list[str] = []  # fields that cannot change because guests have booked
    declarations_accepted: bool = False


class SubmitIn(BaseModel):
    declarations: bool = False  # the host ticks the legal checkboxes on the last step


class SubmitOut(BaseModel):
    party: PartyOut
    warnings: list[str]  # things worth a second look that do not block submitting


class PhotoOrderIn(BaseModel):
    photo_ids: list[uuid.UUID] = Field(min_length=1, max_length=8)


class PartySummary(BaseModel):
    id: uuid.UUID
    status: PartyStatus
    title: str
    start_at: datetime | None
    area_label: str | None
    seats_sold: int
    capacity: int | None
    cover_url: str | None


class RejectIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class AdminPartyRow(BaseModel):
    host_new: bool = True  # has not yet earned trust
    host_strikes: int = 0
    was_live_before: bool = False  # pulled back after reports or an edit, not a first submission
    id: uuid.UUID
    title: str
    status: PartyStatus
    host_username: str
    start_at: datetime | None
    submitted_at: datetime
