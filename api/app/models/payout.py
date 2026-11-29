import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import PayoutStatus


class Payout(Entity):
    """The host's money for one party. One row per party, so the job can run twice safely."""

    __tablename__ = "payouts"
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id"), unique=True)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    amount_paise: Mapped[int]
    status: Mapped[PayoutStatus] = mapped_column(str_enum(PayoutStatus), default=PayoutStatus.held)
    release_after: Mapped[datetime]
    released_at: Mapped[datetime | None] = mapped_column(default=None)
    paid_at: Mapped[datetime | None] = mapped_column(default=None)
    payment_reference: Mapped[str | None] = mapped_column(String(64), default=None)  # bank UTR
    paid_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)

    __table_args__ = (CheckConstraint("amount_paise >= 0", name="amount"),)
