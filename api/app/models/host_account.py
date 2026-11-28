import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import Timestamps


class HostAccount(Timestamps, Base):
    """Money-side facts about a host. One row per host, keyed by the user id.

    P2 added the commission override; P3 fills in the payout handle and agreement (onboarding).
    """

    __tablename__ = "host_accounts"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    payout_handle: Mapped[str | None] = mapped_column(String(100), default=None)
    agreement_at: Mapped[datetime | None] = mapped_column(default=None)
    # Set when an existing handle is replaced; payouts wait out a cooldown after that.
    payout_handle_changed_at: Mapped[datetime | None] = mapped_column(default=None)
    # Launch offer: this commission replaces the platform rate until override_until.
    commission_bps_override: Mapped[int | None] = mapped_column(default=None)
    override_until: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        CheckConstraint(
            "commission_bps_override IS NULL OR commission_bps_override BETWEEN 0 AND 2500",
            name="override_range",
        ),
        # A special deal always has an end date, so nobody keeps a discount by accident.
        CheckConstraint(
            "(commission_bps_override IS NULL) = (override_until IS NULL)", name="override_pair"
        ),
    )
