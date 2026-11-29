import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import PushStatus


class PushSubscription(Entity):
    """One browser or phone that agreed to receive alerts. The endpoint is a secret address."""

    __tablename__ = "push_subscriptions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(600), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    user_agent: Mapped[str] = mapped_column(String(200), default="")
    last_ok_at: Mapped[datetime | None] = mapped_column(default=None)


class PushOutbox(Entity):
    """An alert waiting to go to a person's devices; written in the same transaction as the
    event, sent by a worker with retries (same idea as the email outbox)."""

    __tablename__ = "push_outbox"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(300))  # where a tap on the alert opens
    status: Mapped[PushStatus] = mapped_column(str_enum(PushStatus), default=PushStatus.pending)
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime]

    __table_args__ = (Index("ix_push_outbox_status_next_attempt_at", "status", "next_attempt_at"),)
