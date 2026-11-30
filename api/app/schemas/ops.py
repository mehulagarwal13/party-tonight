import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import DisputeStatus, PartyStatus, SupportCategory, SupportStatus


# ---- support ----
class SupportIn(BaseModel):
    category: SupportCategory
    subject: str = Field(min_length=3, max_length=120)
    text: str = Field(min_length=5, max_length=2000)
    booking_id: uuid.UUID | None = None


class SupportReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=2000)


class SupportMessageOut(BaseModel):
    from_staff: bool
    text: str
    created_at: datetime


class SupportTicketOut(BaseModel):
    id: uuid.UUID
    category: SupportCategory
    subject: str
    status: SupportStatus
    booking_id: uuid.UUID | None
    updated_at: datetime
    messages: list[SupportMessageOut] = []


class SupportInboxRow(BaseModel):
    id: uuid.UUID
    category: SupportCategory
    subject: str
    status: SupportStatus
    person: str  # the person's name, for the team
    user_id: uuid.UUID
    booking_id: uuid.UUID | None
    updated_at: datetime
    messages: list[SupportMessageOut] = []


# ---- disputes ----
class DisputeIn(BaseModel):
    booking_id: uuid.UUID
    amount_paise: int = Field(ge=0, le=100_000_000)
    reason: str = Field(min_length=3, max_length=200)
    respond_by: datetime | None = None


class DisputeResolveIn(BaseModel):
    status: DisputeStatus
    note: str = Field(default="", max_length=500)


class DisputeOut(BaseModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    party_title: str
    amount_paise: int
    reason: str
    status: DisputeStatus
    respond_by: datetime | None
    note: str
    created_at: datetime
    resolved_at: datetime | None
    from_gateway: bool


# ---- flags ----
class FlagOut(BaseModel):
    key: str
    enabled: bool
    rollout_percent: int
    note: str
    default: bool


class FlagIn(BaseModel):
    enabled: bool
    rollout_percent: int = Field(ge=0, le=100)
    note: str = Field(default="", max_length=200)


# ---- funnel ----
class FunnelStep(BaseModel):
    step: str
    people: int


class FunnelOut(BaseModel):
    since: datetime
    guests: list[FunnelStep]
    hosts: list[FunnelStep]
    party_views: int
    bookings_started: int
    bookings_paid: int


# ---- search and bulk actions ----
class PartyHit(BaseModel):
    id: uuid.UUID
    title: str
    status: PartyStatus
    host_username: str
    start_at: datetime | None
    area_label: str | None
    slug: str | None


class BulkListingsIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    action: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=500)


class BulkReportsIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    note: str = Field(default="", max_length=500)


class BulkResult(BaseModel):
    done: list[uuid.UUID]
    failed: dict[str, str]  # id -> why
