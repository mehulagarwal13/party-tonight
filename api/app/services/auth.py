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
from app.models.password_reset import PasswordReset
from app.models.profile import Profile
from app.models.user import RefreshToken, User
from app.schemas.auth import RegisterIn, TokenOut
from app.services import consent, promotions
from app.services.mailer import link, queue_email, request_email_verification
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


async def register(
    session: AsyncSession, data: RegisterIn, ip: str | None = None, user_agent: str | None = None
) -> TokenOut:
    if age_years(data.dob, clock.utcnow().date()) < 18:
        raise ApiError(422, "underage", "You must be 18 or older to join.", {"dob": "Must be 18+"})
    user = User(
        email=data.email.lower(),
        password_hash=await hash_password(data.password),
        terms_accepted_at=clock.utcnow(),
    )
    session.add(user)
    try:
        await session.flush()
        profile = Profile(
            user_id=user.id, username=data.username, full_name=data.full_name, dob=data.dob
        )
        await promotions.attach_referrer(session, profile, data.referral_code)
        session.add(profile)
        await session.flush()
    except IntegrityError as exc:
        # The unique constraints are the source of truth; no racy pre-check.
        field = "username" if "username" in str(exc.orig) else "email"
        raise ApiError(
            409, f"{field}_taken", f"That {field} is already in use.", {field: "Already in use"}
        ) from exc
    await consent.record_signup_terms(session, user.id, data.full_name, ip, user_agent)
    await request_email_verification(session, user.id)  # a confirmation link, sent shortly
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
    if row[1] == ProfileStatus.deleted:  # same answer as a wrong password
        raise ApiError(401, "invalid_credentials", "Wrong email or password.")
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


RESET_TTL = timedelta(minutes=30)


async def request_password_reset(session: AsyncSession, email: str) -> None:
    """Send a reset link if the email belongs to an active account. The caller answers the same
    way either way, so this cannot be used to find out who has an account."""
    row = (
        await session.execute(
            select(User.id, Profile.status)
            .join(Profile, Profile.user_id == User.id)
            .where(User.email == email.lower())
        )
    ).one_or_none()
    if row is None or row[1] != ProfileStatus.active:
        return
    now = clock.utcnow()
    # Older links stay valid until they expire: otherwise a stranger could keep cancelling the
    # owner's link by asking again. Using any one link spends all of them (see reset_password).
    raw = secrets.token_urlsafe(32)
    session.add(
        PasswordReset(user_id=row[0], token_hash=_hash_token(raw), expires_at=now + RESET_TTL)
    )
    await session.flush()
    await queue_email(
        session,
        to=email.lower(),
        subject="Reset your Project Party password",
        heading="Reset your password",
        paragraphs=[
            "Tap the button to choose a new password. The link works for 30 minutes.",
            "If you did not ask for this, ignore this email: nothing changes.",
        ],
        button=("Choose a new password", link(f"/reset-password?token={raw}")),
        user_id=row[0],
    )


async def reset_password(session: AsyncSession, token: str, password: str) -> None:
    now = clock.utcnow()
    reset = await session.scalar(
        select(PasswordReset).where(PasswordReset.token_hash == _hash_token(token))
    )
    bad = ApiError(400, "invalid_reset", "This link is not valid any more. Ask for a new one.")
    if reset is None or reset.used_at is not None or reset.expires_at <= now:
        raise bad
    claimed = await session.execute(  # a link works once, even if used twice at the same moment
        update(PasswordReset)
        .where(PasswordReset.id == reset.id, PasswordReset.used_at.is_(None))
        .values(used_at=now)
    )
    if cast("CursorResult[Any]", claimed).rowcount == 0:
        raise bad
    await session.execute(
        update(User)
        .where(User.id == reset.user_id)
        .values(password_hash=await hash_password(password))
    )
    await session.execute(  # every other link for this person dies with the password change
        update(PasswordReset)
        .where(PasswordReset.user_id == reset.user_id, PasswordReset.used_at.is_(None))
        .values(used_at=now)
    )
    await session.execute(  # everyone signed in with the old password is signed out
        update(RefreshToken)
        .where(RefreshToken.user_id == reset.user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
