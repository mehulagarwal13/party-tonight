import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import Entity, Timestamps, str_enum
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


class Party(Entity):
    __tablename__ = "parties"
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    slug: Mapped[str | None] = mapped_column(String(100), unique=True, default=None)
    title: Mapped[str] = mapped_column(String(60))
    type: Mapped[PartyType | None] = mapped_column(str_enum(PartyType), default=None)
    description: Mapped[str] = mapped_column(Text, default="")
    vibe_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    venue_type: Mapped[VenueType | None] = mapped_column(str_enum(VenueType), default=None)
    start_at: Mapped[datetime | None] = mapped_column(default=None)
    end_at: Mapped[datetime | None] = mapped_column(default=None)
    capacity: Mapped[int | None] = mapped_column(default=None)
    min_age: Mapped[int] = mapped_column(default=18)
    alcohol_policy: Mapped[AlcoholPolicy] = mapped_column(
        str_enum(AlcoholPolicy), default=AlcoholPolicy.none
    )
    food: Mapped[FoodOption] = mapped_column(str_enum(FoodOption), default=FoodOption.none)
    dress_code: Mapped[str | None] = mapped_column(String(100), default=None)
    rules: Mapped[list[str]] = mapped_column(JSON, default=list)
    booking_mode: Mapped[BookingMode] = mapped_column(
        str_enum(BookingMode), default=BookingMode.instant
    )
    gender_mode: Mapped[GenderMode] = mapped_column(str_enum(GenderMode), default=GenderMode.off)
    cancellation_policy: Mapped[CancellationPolicy] = mapped_column(
        str_enum(CancellationPolicy), default=CancellationPolicy.moderate
    )
    status: Mapped[PartyStatus] = mapped_column(str_enum(PartyStatus), default=PartyStatus.draft)
    rejection_reason: Mapped[str | None] = mapped_column(String(500), default=None)
    area_label: Mapped[str | None] = mapped_column(String(80), default=None)
    lat: Mapped[float | None] = mapped_column(default=None)
    lng: Mapped[float | None] = mapped_column(default=None)
    playlist_url: Mapped[str | None] = mapped_column(String(300), default=None)
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    declarations_accepted_at: Mapped[datetime | None] = mapped_column(default=None)
    cancelled_at: Mapped[datetime | None] = mapped_column(default=None)
    cancel_reason: Mapped[str | None] = mapped_column(String(300), default=None)
    series_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None, index=True)  # repeats

    __table_args__ = (Index("ix_parties_status_start_at_id", "status", "start_at", "id"),)


class PartyPrivate(Timestamps, Base):
    """The exact address, kept apart so it is never selected by accident."""

    __tablename__ = "party_private"
    party_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parties.id", ondelete="CASCADE"), primary_key=True
    )
    full_address: Mapped[str] = mapped_column(String(300), default="")
    address_notes: Mapped[str] = mapped_column(String(300), default="")
    permit_path: Mapped[str | None] = mapped_column(String(255), default=None)


class PartyPhoto(Entity):
    __tablename__ = "party_photos"
    party_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parties.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(255))
    position: Mapped[int] = mapped_column(default=0)


class TicketTier(Entity):
    __tablename__ = "ticket_tiers"
    party_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parties.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    price_paise: Mapped[int]
    quantity: Mapped[int]
    sold: Mapped[int] = mapped_column(default=0)
    held: Mapped[int] = mapped_column(default=0)
    sale_ends_at: Mapped[datetime | None] = mapped_column(default=None)
    position: Mapped[int] = mapped_column(default=0)

    # The database refuses overselling even if application code has a bug.
    __table_args__ = (
        CheckConstraint("sold >= 0 AND held >= 0 AND sold + held <= quantity", name="seats"),
        CheckConstraint("price_paise >= 0", name="price"),
        CheckConstraint("quantity >= 1", name="quantity"),
    )
