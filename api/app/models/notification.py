import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import NotificationKind


class Notification(Entity):
    """An in-app message. Email and SMS are log-only stand-ins until a paid provider exists."""

    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[NotificationKind] = mapped_column(str_enum(NotificationKind))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(500))
    data: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # Set for messages that must go out only once per person and thing (reminders, rating asks).
    ref_id: Mapped[uuid.UUID | None] = mapped_column(default=None)
    read_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        UniqueConstraint("user_id", "kind", "ref_id", name="once_per_ref"),
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
    )
