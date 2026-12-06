import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text, event
from sqlalchemy import text as sql
from sqlalchemy.orm import Mapped, Mapper, mapped_column

from app.models.base import Entity, str_enum


class ConsentKind(StrEnum):
    terms = "terms"  # platform terms and privacy policy, at signup
    host_agreement = "host_agreement"  # the host's standing agreement with the platform
    host_party_declaration = "host_party_declaration"  # per listing, when it goes for review
    guest_party_waiver = "guest_party_waiver"  # per party, before a seat is booked or paid


class ConsentRecord(Entity):
    """One signed agreement. Append-only: a row is never edited or deleted.

    `text` is the exact words shown (acknowledgement labels included) and `text_sha256` its hash,
    so a later dispute can prove what the person agreed to even after the template changes.
    """

    __tablename__ = "consent_records"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[ConsentKind] = mapped_column(str_enum(ConsentKind))
    version: Mapped[str] = mapped_column(String(30))
    text_sha256: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    party_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("parties.id"), default=None)
    # Reserved for per-booking records; a waiver covers the whole party, so it is not filled yet.
    booking_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bookings.id"), default=None)
    signed_name: Mapped[str] = mapped_column(String(100))
    accepted_at: Mapped[datetime]
    ip: Mapped[str | None] = mapped_column(String(45), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(300), default=None)
    # The boxes ticked and the choices made: {"acknowledged": [...], "choices": {...}}.
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    __table_args__ = (
        # Signing twice is a no-op. Two partial indexes because NULL party ids never collide.
        Index(
            "uq_consent_records_party_signature",
            "user_id", "kind", "version", "text_sha256", "party_id",
            unique=True,
            sqlite_where=sql("party_id IS NOT NULL"),
            postgresql_where=sql("party_id IS NOT NULL"),
        ),
        Index(
            "uq_consent_records_global_signature",
            "user_id", "kind", "version", "text_sha256",
            unique=True,
            sqlite_where=sql("party_id IS NULL"),
            postgresql_where=sql("party_id IS NULL"),
        ),
        Index("ix_consent_records_party_id", "party_id"),
    )  # fmt: skip


@event.listens_for(ConsentRecord, "before_update")
@event.listens_for(ConsentRecord, "before_delete")
def _append_only(_mapper: Mapper[Any], _conn: Any, _row: ConsentRecord) -> None:
    raise ValueError("Consent records are append-only.")
