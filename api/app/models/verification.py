import uuid
from datetime import date, datetime

from sqlalchemy import JSON, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import VerificationStatus


class Verification(Entity):
    """A person's face verification: the result, the declared date of birth, how well the live
    photos matched the profile picture, and, only for a doubtful match, the selfie an admin looks
    at (private, deleted the moment the request is decided)."""

    __tablename__ = "verifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    declared_dob: Mapped[date]
    status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus), default=VerificationStatus.pending
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)
    reason: Mapped[str | None] = mapped_column(String(500), default=None)
    selfie_key: Mapped[str | None] = mapped_column(String(200), default=None)
    # Face check: a 128-number signature of the verified face (a biometric: kept only for verified
    # people, to stop one person opening several accounts; wiped on rejection and on deletion).
    face_embedding: Mapped[list[float] | None] = mapped_column(
        JSON(none_as_null=True), default=None
    )
    face_score: Mapped[float | None] = mapped_column(default=None)  # match to the profile photo
    review_notes: Mapped[str | None] = mapped_column(
        String(500), default=None
    )  # why an admin looks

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


class FaceChallenge(Entity):
    """One live face check: which head turns were asked for, valid once, for a few minutes."""

    __tablename__ = "face_challenges"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    steps: Mapped[list[str]] = mapped_column(JSON)  # e.g. ["straight", "left", "right"]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(default=None)
    outcome: Mapped[str | None] = mapped_column(String(40), default=None)
