import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import SupportCategory, SupportStatus


class SupportTicket(Entity):
    __tablename__ = "support_tickets"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[SupportCategory] = mapped_column(str_enum(SupportCategory))
    subject: Mapped[str] = mapped_column(String(120))
    booking_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bookings.id"), default=None)
    status: Mapped[SupportStatus] = mapped_column(
        str_enum(SupportStatus), default=SupportStatus.open
    )
    __table_args__ = (Index("ix_support_tickets_status_created_at", "status", "created_at"),)


class SupportMessage(Entity):
    __tablename__ = "support_messages"
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    from_staff: Mapped[bool] = mapped_column(default=False)
    text: Mapped[str] = mapped_column(Text)
