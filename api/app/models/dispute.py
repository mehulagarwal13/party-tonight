import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import DisputeStatus


class Dispute(Entity):
    """A chargeback: a guest's bank asks for a payment back. While one is open, the party's
    payout waits. Opened by the gateway's signed webhook, or logged by an admin by hand."""

    __tablename__ = "disputes"
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"))
    gateway_dispute_id: Mapped[str | None] = mapped_column(String(100), unique=True, default=None)
    amount_paise: Mapped[int]
    reason: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[DisputeStatus] = mapped_column(
        str_enum(DisputeStatus), default=DisputeStatus.open
    )
    respond_by: Mapped[datetime | None] = mapped_column(default=None)
    note: Mapped[str] = mapped_column(String(500), default="")
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="amount"),
        Index("ix_disputes_status", "status"),
    )
