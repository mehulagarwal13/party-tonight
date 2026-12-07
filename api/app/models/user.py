import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, Uuid, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import Role


class User(Entity):
    """Credentials only. Everything shown to other people lives in Profile."""

    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored lowercase
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, default=None)
    phone_verified_at: Mapped[datetime | None] = mapped_column(default=None)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(str_enum(Role), default=Role.user)
    terms_accepted_at: Mapped[datetime | None] = mapped_column(default=None)
    email_verified_at: Mapped[datetime | None] = mapped_column(default=None)
    email_notifications: Mapped[bool] = mapped_column(default=True)  # booking and payout emails
    # WhatsApp needs a clear opt-in (WhatsApp's rules), so it starts off.
    whatsapp_alerts: Mapped[bool] = mapped_column(default=False, server_default=false())


class RefreshToken(Entity):
    """Opaque refresh tokens, stored hashed. One family per login; reuse revokes the family."""

    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
