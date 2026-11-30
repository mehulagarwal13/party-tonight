import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import CreditReason, PromoKind


class PromoCode(Entity):
    """A discount code. A host's code (host_id set) is paid for by that host; a platform code
    (host_id empty, made by an admin) is paid for by us and topped up to the host at payout."""

    __tablename__ = "promo_codes"
    code: Mapped[str] = mapped_column(String(20), unique=True)  # upper case
    host_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    party_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("parties.id"), default=None)
    kind: Mapped[PromoKind] = mapped_column(str_enum(PromoKind))
    value: Mapped[int]  # percent (1-100) or paise
    max_uses: Mapped[int | None] = mapped_column(default=None)
    used: Mapped[int] = mapped_column(default=0)
    first_booking_only: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    active: Mapped[bool] = mapped_column(default=True)

    __table_args__ = (
        CheckConstraint("value >= 1", name="value"),
        CheckConstraint("kind != 'percent' OR value <= 100", name="percent"),
        CheckConstraint("used >= 0 AND (max_uses IS NULL OR used <= max_uses)", name="uses"),
        Index("ix_promo_codes_host_id", "host_id"),
    )


class CreditEntry(Entity):
    """Every movement of a wallet, so a balance can always be explained."""

    __tablename__ = "credit_entries"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    delta_paise: Mapped[int]
    reason: Mapped[CreditReason] = mapped_column(str_enum(CreditReason))
    booking_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bookings.id"), default=None)
    note: Mapped[str] = mapped_column(String(120), default="")
