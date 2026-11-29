import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class Conversation(Entity):
    """One thread between a guest and a party's host. Only these two people can ever read it."""

    __tablename__ = "conversations"
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id"))
    guest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    last_message_at: Mapped[datetime | None] = mapped_column(default=None)
    last_message_preview: Mapped[str] = mapped_column(String(100), default="")
    guest_unread: Mapped[int] = mapped_column(default=0)
    host_unread: Mapped[int] = mapped_column(default=0)
    message_count: Mapped[int] = mapped_column(default=0)

    __table_args__ = (
        UniqueConstraint("party_id", "guest_id", name="one_thread_per_guest_and_party"),
        Index("ix_conversations_guest_id_last_message_at", "guest_id", "last_message_at"),
        Index("ix_conversations_host_id_last_message_at", "host_id", "last_message_at"),
    )


class Message(Entity):
    __tablename__ = "messages"
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"))
    sender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(String(1000))
    seq: Mapped[int]  # 1, 2, 3 ... within the thread: the order never depends on timestamps

    __table_args__ = (
        UniqueConstraint("conversation_id", "seq", name="one_seq_per_thread"),
        Index("ix_messages_conversation_id_seq", "conversation_id", "seq"),
    )
