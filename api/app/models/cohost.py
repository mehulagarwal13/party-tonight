import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class CoHost(Entity):
    """Door staff with an account: once accepted, this person can see the guest list and check
    people in for ONE party. They cannot edit it, cancel it, see money or message guests."""

    __tablename__ = "co_hosts"
    party_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parties.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    invited_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    accepted_at: Mapped[datetime | None] = mapped_column(default=None)
    __table_args__ = (UniqueConstraint("party_id", "user_id", name="one_invite_per_person"),)
