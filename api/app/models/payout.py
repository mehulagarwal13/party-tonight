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
    # Set when it is released, so the ledger and the host statement never move afterwards.
    revenue_paise: Mapped[int] = mapped_column(default=0)  # our fee and commission on this party
    topup_paise: Mapped[int] = mapped_column(default=0)  # the part of amount that we fund
    tds_paise: Mapped[int] = mapped_column(default=0)  # section 194-O tax kept back from amount
    # Automatic transfer: attempts so far, when to try next (or when a claim goes stale), why not.
    attempts: Mapped[int] = mapped_column(default=0)  # only ever goes up: it keys each attempt
    retry_from: Mapped[int] = mapped_column(default=0)  # an admin's retry gives a fresh budget
    next_attempt_at: Mapped[datetime | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(String(300), default=None)
    gateway_ref: Mapped[str | None] = mapped_column(String(255), default=None)  # for polling
    # A payout above the automatic ceiling needs an admin's approval before it is sent.
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    approved_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="amount"),
        CheckConstraint(
            "revenue_paise >= 0 AND topup_paise >= 0 AND tds_paise >= 0"
            " AND tds_paise <= amount_paise",
            name="money_parts",
        ),
    )
