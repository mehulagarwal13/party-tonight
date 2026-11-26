import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import VerificationStatus


class Verification(Entity):
    """A person's request to be verified. We keep the result and the declared date of birth,
    never any ID image."""

    __tablename__ = "verifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    declared_dob: Mapped[date]
    status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus), default=VerificationStatus.pending
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)
    reason: Mapped[str | None] = mapped_column(String(500), default=None)

    __table_args__ = (Index("ix_verifications_status_created_at", "status", "created_at"),)


class OtpCode(Entity):
    """A phone verification code, stored hashed. Short-lived and limited to a few attempts."""

    __tablename__ = "otp_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    phone: Mapped[str] = mapped_column(String(20))
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
    attempts: Mapped[int] = mapped_column(default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("ix_otp_codes_phone_created_at", "phone", "created_at"),)
