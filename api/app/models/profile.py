import uuid
from datetime import date

from sqlalchemy import JSON, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import Timestamps, str_enum
from app.models.enums import ProfileStatus, VerificationStatus


class Profile(Timestamps, Base):
    """One per user. Public pages show only a safe subset (see the /u/{username} view)."""

    __tablename__ = "profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    username: Mapped[str] = mapped_column(String(30), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))  # never public
    dob: Mapped[date]  # never public; only an age range is
    photo_path: Mapped[str | None] = mapped_column(String(255), default=None)
    gender: Mapped[str | None] = mapped_column(String(20), default=None)
    bio: Mapped[str] = mapped_column(String(500), default="")
    interests: Mapped[list[str]] = mapped_column(JSON, default=list)
    city: Mapped[str | None] = mapped_column(String(60), default=None)
    is_host: Mapped[bool] = mapped_column(default=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus), default=VerificationStatus.none
    )
    rating_avg: Mapped[float] = mapped_column(default=0.0)
    rating_count: Mapped[int] = mapped_column(default=0)
    strikes: Mapped[int] = mapped_column(default=0)
    status: Mapped[ProfileStatus] = mapped_column(
        str_enum(ProfileStatus), default=ProfileStatus.active
    )
