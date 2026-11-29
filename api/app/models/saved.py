import uuid

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity


class SavedParty(Entity):
    """A party someone bookmarked to come back to."""

    __tablename__ = "saved_parties"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id"))

    __table_args__ = (
        UniqueConstraint("user_id", "party_id", name="one_save_per_party"),
        Index("ix_saved_parties_party_id", "party_id"),
    )
