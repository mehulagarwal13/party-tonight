import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class Block(Entity):
    """One person asked not to deal with another: no bookings, no messages, no parties in their
    feed, in either direction. Existing paid bookings are never touched by a block."""

    __tablename__ = "blocks"
    blocker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    blocked_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("blocker_id", "blocked_id", name="one_block_per_pair"),
        CheckConstraint("blocker_id != blocked_id", name="not_yourself"),
        Index("ix_blocks_blocked_id", "blocked_id"),
    )
