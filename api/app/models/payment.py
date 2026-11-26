import uuid
from typing import Any

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import PaymentStatus


class Payment(Entity):
    """One gateway order for a booking. Money is integer paise."""

    __tablename__ = "payments"
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"))
    gateway: Mapped[str] = mapped_column(String(32))
    gateway_order_id: Mapped[str] = mapped_column(String(100), unique=True)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(100), unique=True, default=None)
    status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus), default=PaymentStatus.created
    )
    amount_paise: Mapped[int]
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="amount"),
        Index("ix_payments_booking_id", "booking_id"),
        # At most one open order per booking, even under parallel calls.
        Index(
            "uq_payments_one_open_per_booking",
            "booking_id",
            unique=True,
            sqlite_where=text("status = 'created'"),
            postgresql_where=text("status = 'created'"),
        ),
    )


class WebhookEvent(Entity):
    """Every gateway event we have processed. The unique key makes replays harmless."""

    __tablename__ = "webhook_events"
    provider: Mapped[str] = mapped_column(String(32))
    event_id: Mapped[str] = mapped_column(String(100))

    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event"),)
