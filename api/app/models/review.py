import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import ReportCategory, ReportStatus, ReviewRole


class Review(Entity):
    """One review per author, party and subject: the database enforces it."""

    __tablename__ = "reviews"
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[ReviewRole] = mapped_column(str_enum(ReviewRole))
    stars: Mapped[int]
    text: Mapped[str] = mapped_column(String(500), default="")

    __table_args__ = (
        CheckConstraint("stars BETWEEN 1 AND 5", name="stars"),
        UniqueConstraint("party_id", "author_id", "subject_id", name="one_review_each"),
    )


class Report(Entity):
    """A safety or trust report. While one is open, the party's payout stays held."""

    __tablename__ = "reports"
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    party_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("parties.id"), default=None)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    category: Mapped[ReportCategory] = mapped_column(str_enum(ReportCategory))
    details: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[ReportStatus] = mapped_column(str_enum(ReportStatus), default=ReportStatus.open)
    urgent: Mapped[bool] = mapped_column(default=False)
    admin_notes: Mapped[str | None] = mapped_column(String(1000), default=None)

    __table_args__ = (Index("ix_reports_party_id_status", "party_id", "status"),)
