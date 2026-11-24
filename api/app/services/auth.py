import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.enums import ProfileStatus
from app.models.profile import Profile
from app.models.user import RefreshToken, User
from app.schemas.auth import RegisterIn, TokenOut
from app.services.verification import age_years


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _issue(session: AsyncSession, user_id: uuid.UUID, family_id: uuid.UUID) -> TokenOut:
    settings = get_settings()
    raw = secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            user_id=user_id,
            family_id=family_id,
            token_hash=_hash_token(raw),
            expires_at=clock.utcnow() + timedelta(days=settings.refresh_ttl_days),
        )
    )
    await session.flush()
    return TokenOut(
        access_token=create_access_token(user_id),
        refresh_token=raw,
        expires_in=settings.access_ttl_min * 60,
    )


async def register(session: AsyncSession, data: RegisterIn) -> TokenOut:
    if age_years(data.dob, clock.utcnow().date()) < 18:
        raise ApiError(422, "underage", "You must be 18 or older to join.", {"dob": "Must be 18+"})
    user = User(email=data.email.lower(), password_hash=await hash_password(data.password))
    session.add(user)
    try:
        await session.flush()
        session.add(
            Profile(user_id=user.id, username=data.username, full_name=data.full_name, dob=data.dob)
        )
        await session.flush()
    except IntegrityError as exc:
        # The unique constraints are the source of truth; no racy pre-check.
        field = "username" if "username" in str(exc.orig) else "email"
        raise ApiError(
            409, f"{field}_taken", f"That {field} is already in use.", {field: "Already in use"}
        ) from exc
    return await _issue(session, user.id, uuid.uuid4())


async def login(session: AsyncSession, email: str, password: str) -> TokenOut:
    row = (
        await session.execute(
            select(User, Profile.status)
            .join(Profile, Profile.user_id == User.id)
            .where(User.email == email.lower())
        )
    ).one_or_none()
    user = row[0] if row else None
    if not await verify_password(password, user.password_hash if user else None):
        raise ApiError(401, "invalid_credentials", "Wrong email or password.")
    assert row is not None and user is not None
    if row[1] == ProfileStatus.suspended:
        raise ApiError(403, "suspended", "This account is suspended.")
    return await _issue(session, user.id, uuid.uuid4())


async def _find_token(session: AsyncSession, token: str) -> RefreshToken | None:
    q = select(RefreshToken).where(RefreshToken.token_hash == _hash_token(token))
    return (await session.execute(q)).scalar_one_or_none()


async def refresh(session: AsyncSession, token: str) -> TokenOut | None:
    """Rotate a refresh token. Returns None when it must be rejected.

    Returns None (not an exception) so the caller can still commit the family revocation done
    on reuse: raising would roll it back.
    """
    now = clock.utcnow()
    row = await _find_token(session, token)
    if row is None or row.expires_at <= now:
        return None
    # Atomic claim: only one caller can flip revoked_at from NULL, so a token is used once.
    claimed = cast(
        "CursorResult[Any]",
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.id == row.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        ),
    )
    if claimed.rowcount == 0:  # already used: someone replayed it, so end the whole login
        await _revoke_family(session, row.family_id)
        return None
    return await _issue(session, row.user_id, row.family_id)


async def logout(session: AsyncSession, token: str) -> None:
    row = await _find_token(session, token)
    if row is not None:
        await _revoke_family(session, row.family_id)


async def _revoke_family(session: AsyncSession, family_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.utcnow())
    )
