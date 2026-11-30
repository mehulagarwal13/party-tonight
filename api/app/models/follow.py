import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class Follow(Entity):
    """Someone follows a host and hears when that host has a new party."""

    __tablename__ = "follows"
    follower_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    __table_args__ = (
        UniqueConstraint("follower_id", "host_id", name="one_follow_per_pair"),
        CheckConstraint("follower_id != host_id", name="not_yourself"),
        Index("ix_follows_host_id", "host_id"),
    )
