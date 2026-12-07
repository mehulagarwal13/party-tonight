import uuid
from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, Uuid, true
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
    # Set while the host meets the Superhost targets (services/superhost.py, checked hourly).
    superhost_since: Mapped[datetime | None] = mapped_column(default=None)
    # Friends (people who follow each other) see which parties this person is going to.
    share_going: Mapped[bool] = mapped_column(default=True, server_default=true())
    verification_status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus), default=VerificationStatus.none
    )
    rating_avg: Mapped[float] = mapped_column(default=0.0)
    rating_count: Mapped[int] = mapped_column(default=0)
    strikes: Mapped[int] = mapped_column(default=0)
    credit_paise: Mapped[int] = mapped_column(
        default=0
    )  # wallet: referral rewards, spent at booking
    referral_code: Mapped[str | None] = mapped_column(String(12), unique=True, default=None)
    referred_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    referral_rewarded_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[ProfileStatus] = mapped_column(
        str_enum(ProfileStatus), default=ProfileStatus.active
    )

    __table_args__ = (CheckConstraint("credit_paise >= 0", name="credit"),)
