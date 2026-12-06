import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import Entity, Timestamps, str_enum


class PointReason(StrEnum):
    attended = "attended"  # guest checked in at a finished party (ref: booking)
    first_attended = "first_attended"  # the first party ever (ref: the person)
    host_party = "host_party"  # a finished party with enough paying guests (ref: party)
    host_guests = "host_guests"  # per checked-in guest, capped per party (ref: party)
    referral_referrer = "referral_referrer"  # a friend's referral reward fired (ref: friend)
    referral_friend = "referral_friend"  # the friend's own bonus (ref: friend)
    review = "review"  # a review written (ref: review)
    streak = "streak"  # a going-out streak milestone (ref: the week it was reached)
    quest = "quest"  # a monthly quest finished (ref: the quest and month)
    admin_adjust = "admin_adjust"  # a person on our team (ref: a fresh id)
    revoked = "revoked"  # takes an earlier entry back (ref: that entry)
    redeemed = "redeemed"  # turned into wallet credit (ref: a fresh id); never lowers the level


class PointEntry(Entity):
    """Append-only: a person's points are the sum of their entries. The unique key makes every
    award idempotent: the same fact can never pay twice, however often the job runs."""

    __tablename__ = "point_entries"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    points: Mapped[int]  # signed
    reason: Mapped[PointReason] = mapped_column(str_enum(PointReason))
    ref_id: Mapped[uuid.UUID] = mapped_column(Uuid)  # the fact that earned it
    earned_at: Mapped[datetime]  # when the fact happened (party end, review time), not when paid
    note: Mapped[str] = mapped_column(String(120), default="")

    __table_args__ = (
        UniqueConstraint("user_id", "reason", "ref_id", name="once_per_fact"),
        CheckConstraint("points != 0", name="points"),
        Index("ix_point_entries_earned_at_user_id", "earned_at", "user_id"),
    )


class PointsAccount(Timestamps, Base):
    """A cache of the entries, changed in the same transaction as they are: what can be spent
    (balance), what sets the level (lifetime: never lowered by spending) and the opt-out."""

    __tablename__ = "points_accounts"
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    balance: Mapped[int] = mapped_column(default=0)
    lifetime: Mapped[int] = mapped_column(default=0)
    hidden: Mapped[bool] = mapped_column(default=False)  # off the leaderboard

    __table_args__ = (CheckConstraint("balance >= 0 AND lifetime >= 0", name="balance"),)
