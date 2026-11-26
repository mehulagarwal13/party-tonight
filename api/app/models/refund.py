import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import RefundReason, RefundStatus


class Refund(Entity):
    """One refund per (booking, reason): a repeated call can never refund twice."""

    __tablename__ = "refunds"
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"))
    reason: Mapped[RefundReason] = mapped_column(str_enum(RefundReason))
    ticket_paise: Mapped[int]  # the ticket part that went back
    fee_paise: Mapped[int]  # the platform-fee part that went back
    amount_paise: Mapped[int]  # ticket + fee
    status: Mapped[RefundStatus] = mapped_column(
        str_enum(RefundStatus), default=RefundStatus.pending
    )
    gateway_ref: Mapped[str | None] = mapped_column(String(100), default=None)

    __table_args__ = (
        UniqueConstraint("booking_id", "reason", name="one_per_reason"),
        CheckConstraint(
            "amount_paise >= 0 AND ticket_paise >= 0 AND fee_paise >= 0", name="amounts"
        ),
    )
