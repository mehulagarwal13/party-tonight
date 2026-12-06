import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.offer import OfferKind, OfferScope, OfferStatus


class OfferBody(BaseModel):
    """Everything an admin sets on an offer. Cross-field rules live in services/offers.check."""

    title: str = Field(min_length=2, max_length=80)
    subtitle: str = Field(default="", max_length=120)
    kind: OfferKind
    value: int = Field(ge=1, le=10_000_000)  # percent (1-100) or paise
    max_discount_paise: int | None = Field(default=None, ge=1, le=10_000_000)
    min_ticket_paise: int = Field(default=0, ge=0, le=10_000_000)
    starts_at: datetime
    ends_at: datetime
    scope: OfferScope = OfferScope.all
    party_ids: list[uuid.UUID] = Field(default=[], max_length=100)
    host_ids: list[uuid.UUID] = Field(default=[], max_length=100)
    host_usernames: list[str] = Field(
        default=[], max_length=100
    )  # input only: turned into host_ids
    area: str | None = Field(default=None, max_length=80)
    first_booking_only: bool = False
    per_user_limit: int | None = Field(default=1, ge=1, le=100)  # None: unlimited
    budget_paise: int | None = Field(default=None, ge=1, le=1_000_000_000)  # None: no cap
    flash: bool = False
    badge_text: str = Field(default="", max_length=24)
    priority: int = Field(default=0, ge=0, le=100)


class OfferPatch(BaseModel):
    """Only the fields that are sent change."""

    title: str | None = Field(default=None, min_length=2, max_length=80)
    subtitle: str | None = Field(default=None, max_length=120)
    kind: OfferKind | None = None
    value: int | None = Field(default=None, ge=1, le=10_000_000)
    max_discount_paise: int | None = Field(default=None, ge=1, le=10_000_000)
    min_ticket_paise: int | None = Field(default=None, ge=0, le=10_000_000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    scope: OfferScope | None = None
    party_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    host_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    host_usernames: list[str] | None = Field(default=None, max_length=100)
    area: str | None = Field(default=None, max_length=80)
    first_booking_only: bool | None = None
    per_user_limit: int | None = Field(default=None, ge=1, le=100)
    budget_paise: int | None = Field(default=None, ge=1, le=1_000_000_000)
    flash: bool | None = None
    badge_text: str | None = Field(default=None, max_length=24)
    priority: int | None = Field(default=None, ge=0, le=100)


class PreviewIn(BaseModel):
    kind: OfferKind
    value: int = Field(ge=1, le=10_000_000)
    max_discount_paise: int | None = Field(default=None, ge=1, le=10_000_000)
    min_ticket_paise: int = Field(default=0, ge=0, le=10_000_000)
    ticket_paise: int = Field(ge=0, le=100_000_000)  # a sample booking total


class PreviewOut(BaseModel):
    headline: str
    applies: bool  # the sample meets the minimum
    discount_paise: int
    price_after_paise: int
    capped_by_platform: bool  # the platform ceiling, not the offer's own cap, set the discount
    platform_ceiling_paise: int


class OfferCard(BaseModel):
    """What the guest-facing app needs to show an offer and match it to parties."""

    id: uuid.UUID
    title: str
    subtitle: str
    headline: str  # "Rs 100 OFF" or "20% OFF up to Rs 100"
    kind: OfferKind
    value: int
    max_discount_paise: int | None
    min_ticket_paise: int
    badge_text: str
    flash: bool
    priority: int
    starts_at: datetime
    ends_at: datetime
    seconds_left: int  # from the server's clock, so a wrong phone clock cannot show a wrong timer
    scope: OfferScope
    party_ids: list[uuid.UUID]  # scope=parties
    host_ids: list[uuid.UUID]  # scope=hosts
    host_usernames: list[str]  # the same hosts by username, which is what a feed card carries
    area: str | None  # scope=area: a party matches when its area contains this text
    first_booking_only: bool


class TierOffer(BaseModel):
    tier_id: uuid.UUID
    price_paise: int
    offer_paise: int
    price_after_paise: int


class PartyOffer(BaseModel):
    offer: OfferCard | None
    tiers: list[TierOffer]
    price_paise: int | None  # the cheapest ticket that gets the offer
    price_after_paise: int | None


class OfferStats(BaseModel):
    redemptions: int  # bookings holding the offer now (paid or waiting to pay)
    used_paise: int  # budget promised to those bookings
    budget_paise: int | None
    bookings: int  # confirmed, checked-in or completed bookings with the offer
    savings_paise: int  # discount given on those bookings
    gross_paise: int  # what those guests paid (ticket plus fee)


class AdminOffer(OfferCard):
    state: str  # live | scheduled | expired | exhausted | paused | ended
    status: OfferStatus
    per_user_limit: int | None
    budget_paise: int | None
    created_at: datetime
    stats: OfferStats
