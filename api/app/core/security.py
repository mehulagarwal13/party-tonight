import asyncio
import uuid
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.core import clock
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError
from app.models.enums import ProfileStatus, Role
from app.models.profile import Profile
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)
_ph = PasswordHasher()  # tests swap in a cheap one


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    role: Role


# --- passwords (argon2 is CPU heavy, so it runs off the event loop) ---


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_ph.hash, password)


@lru_cache
def _dummy_hash() -> str:
    return _ph.hash("not-a-real-password")


async def verify_password(password: str, password_hash: str | None) -> bool:
    """Always does one hash check, even for an unknown user, so timing does not reveal accounts."""

    def check() -> bool:
        try:
            _ph.verify(password_hash or _dummy_hash(), password)
        except (VerificationError, InvalidHashError):
            return False
        return password_hash is not None

    return await asyncio.to_thread(check)


# --- access tokens (short lived; the server loads role and status from the DB each request) ---


def create_access_token(user_id: uuid.UUID) -> str:
    now = clock.utcnow()
    claims = {
        "sub": str(user_id),
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().access_ttl_min),
    }
    return jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> uuid.UUID:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            # Expiry is checked below against our own clock, so frozen test time stays consistent.
            options={"require": ["exp", "sub"], "verify_exp": False, "verify_iat": False},
        )
        if claims.get("typ") != "access":
            raise jwt.InvalidTokenError("wrong token type")
        subject = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise ApiError(401, "invalid_token", "Invalid sign-in token.") from exc
    if claims["exp"] <= clock.utcnow().timestamp():
        raise ApiError(401, "token_expired", "Your session expired. Sign in again.")
    return subject


async def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
) -> CurrentUser:
    """The signed-in caller. Role and suspension come from the DB, so a ban applies at once."""
    if creds is None:
        raise ApiError(401, "not_authenticated", "Sign in to continue.")
    user_id = decode_access_token(creds.credentials)
    row = (
        await session.execute(
            select(User.role, Profile.status)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(401, "invalid_token", "Invalid sign-in token.")
    role, status = row
    if status == ProfileStatus.suspended:
        raise ApiError(403, "suspended", "This account is suspended.")
    if status == ProfileStatus.deleted:
        raise ApiError(401, "invalid_token", "Invalid sign-in token.")
    return CurrentUser(id=user_id, role=role)


async def get_optional_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
) -> CurrentUser | None:
    """Who is looking, if anyone: for public pages that adapt to the viewer (the feed). A missing
    or bad token simply means an anonymous visitor. An EXPIRED one is a 401, so the app refreshes
    and asks again: answered as anonymous, the feed showed hosts the person had blocked."""
    if creds is None:
        return None
    try:
        return await get_current_user(creds, session)
    except ApiError as exc:
        if exc.code == "token_expired":
            raise
        return None


def require_role(role: Role):  # type: ignore[no-untyped-def]
    """Dependency factory: `Depends(require_role(Role.admin))`."""

    async def check(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if user.role != role:
            raise ApiError(403, "forbidden", "You do not have access to this.")
        return user

    return check


OptionalUser = Annotated[CurrentUser | None, Depends(get_optional_user)]
AuthUser = Annotated[CurrentUser, Depends(get_current_user)]  # `user: AuthUser` in endpoints
