import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import Entity, Timestamps, str_enum


class OfferKind(StrEnum):
    percent = "percent"  # value is 1-100
    flat = "flat"  # value is paise off the whole booking


class OfferScope(StrEnum):
    all = "all"
    parties = "parties"  # party_ids
    hosts = "hosts"  # host_ids
    area = "area"  # parties whose area label contains `area`


class OfferStatus(StrEnum):
    active = "active"
    paused = "paused"
    ended = "ended"  # final: an ended offer is never switched back on


class Offer(Entity):
    """A discount WE fund and apply automatically (the guest types nothing). The host earns the
    full price: the discount is topped up to them at payout (bookings.platform_credit_paise).

    Scope targets are small JSON id lists, not a link table: an admin picks a handful of parties
    or hosts, live offers are few and read whole, and an id that no longer exists simply never
    matches. `used_paise` is the budget already promised to bookings; it is only ever changed by
    one conditional UPDATE (services/offers.claim), so parallel bookings cannot overspend."""

    __tablename__ = "offers"
    title: Mapped[str] = mapped_column(String(80))
    subtitle: Mapped[str] = mapped_column(String(120), default="")
    kind: Mapped[OfferKind] = mapped_column(str_enum(OfferKind))
    value: Mapped[int]  # percent (1-100) or paise
    max_discount_paise: Mapped[int | None] = mapped_column(default=None)  # "up to Rs 100 off"
    min_ticket_paise: Mapped[int] = mapped_column(default=0)  # booking total needed to qualify
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    scope: Mapped[OfferScope] = mapped_column(str_enum(OfferScope), default=OfferScope.all)
    party_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    host_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    area: Mapped[str | None] = mapped_column(String(80), default=None)
    first_booking_only: Mapped[bool] = mapped_column(default=False)
    per_user_limit: Mapped[int | None] = mapped_column(default=1)  # None: unlimited
    budget_paise: Mapped[int | None] = mapped_column(default=None)  # None: no cap
    used_paise: Mapped[int] = mapped_column(default=0)
    redemptions: Mapped[int] = mapped_column(default=0)  # bookings holding this offer right now
    flash: Mapped[bool] = mapped_column(default=False)  # the web shows a live countdown
    badge_text: Mapped[str] = mapped_column(String(24), default="")
    priority: Mapped[int] = mapped_column(default=0)  # higher shows first, wins ties
    status: Mapped[OfferStatus] = mapped_column(str_enum(OfferStatus), default=OfferStatus.active)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("value >= 1", name="value"),
        CheckConstraint("kind != 'percent' OR value <= 100", name="percent"),
        CheckConstraint("starts_at < ends_at", name="window"),
        CheckConstraint("min_ticket_paise >= 0", name="min_ticket"),
        CheckConstraint("max_discount_paise IS NULL OR max_discount_paise >= 1", name="cap"),
        CheckConstraint("per_user_limit IS NULL OR per_user_limit >= 1", name="user_limit"),
        CheckConstraint(
            "used_paise >= 0 AND redemptions >= 0"
            " AND (budget_paise IS NULL OR (budget_paise >= 1 AND used_paise <= budget_paise))",
            name="budget",
        ),
        Index("ix_offers_status_ends_at", "status", "ends_at"),
    )


class OfferUse(Timestamps, Base):
    """How many bookings a guest holds with an offer: the per-person limit lives in the database
    (a conditional UPDATE, never read-then-write), so two parallel bookings cannot both pass."""

    __tablename__ = "offer_uses"
    offer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("offers.id", ondelete="CASCADE"), primary_key=True
    )
    guest_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), primary_key=True)
    used: Mapped[int] = mapped_column(default=0)

    __table_args__ = (CheckConstraint("used >= 0", name="used"),)
