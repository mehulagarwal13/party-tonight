import uuid
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import PushStatus


class WhatsAppOutbox(Entity):
    """A WhatsApp message waiting to go, written in the same transaction as the event and sent by
    a worker with retries (the same idea as the email and push outboxes). The phone number is read
    at send time, so a changed or removed number is never messaged."""

    __tablename__ = "whatsapp_outbox"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    template: Mapped[str] = mapped_column(String(40))  # an approved WhatsApp template
    params: Mapped[list[str]] = mapped_column(JSON, default=list)  # its {{1}}, {{2}}, ...
    ref_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)  # what it is about
    status: Mapped[PushStatus] = mapped_column(str_enum(PushStatus), default=PushStatus.pending)
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime]
    last_error: Mapped[str | None] = mapped_column(String(200), default=None)

    __table_args__ = (
        UniqueConstraint("user_id", "template", "ref_id", name="once_per_thing"),
        Index("ix_whatsapp_outbox_status_next_attempt_at", "status", "next_attempt_at"),
    )
