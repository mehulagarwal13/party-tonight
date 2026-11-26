"""Trust gates and the verification flow. OWNER: platform dev (dev-a), S7.

Verified means: an admin approved the person's declared date of birth, their phone number is
confirmed, and they are 18 or older. We store the result, never ID documents.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.security import CurrentUser, get_current_user
from app.models.enums import VerificationStatus
from app.models.host_account import HostAccount
from app.models.profile import Profile
from app.models.user import User
from app.models.verification import Verification
from app.services.audit import write_audit


def age_years(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def age_gate(dob: date, min_age: int, on: date) -> None:
    """Raise 403 `underage` unless the person is at least min_age on that date."""
    if age_years(dob, on) < min_age:
        raise ApiError(403, "underage", f"You must be {min_age} or older for this party.")


async def require_verified(
    user: Annotated[CurrentUser, Depends(get_current_user)], session: DbSession
) -> CurrentUser:
    """Dependency for booking and hosting: identity approved, phone confirmed, 18 or older."""
    if not get_settings().enforce_trust_gates:
        return user
    row = (
        await session.execute(
            select(Profile.verification_status, Profile.dob, User.phone_verified_at)
            .join(User, User.id == Profile.user_id)
            .where(Profile.user_id == user.id)
        )
    ).one()
    status, dob, phone_at = row
    age_gate(dob, 18, clock.utcnow().date())
    missing = {}
    if status != VerificationStatus.verified:
        missing["identity"] = "Get your identity verified"
    if phone_at is None:
        missing["phone"] = "Confirm your phone number"
    if missing:
        raise ApiError(
            403, "not_verified", "Verify your identity and phone number to continue.", missing
        )
    return user


async def require_host(
    user: Annotated[CurrentUser, Depends(require_verified)], session: DbSession
) -> CurrentUser:
    """Dependency for the host side: verified and has finished host onboarding."""
    if not get_settings().enforce_trust_gates:
        return user
    account = await session.get(HostAccount, user.id)
    if account is None or account.agreement_at is None:
        raise ApiError(403, "not_host", "Finish host onboarding to list parties.")
    return user


VerifiedUser = Annotated[CurrentUser, Depends(require_verified)]
HostUser = Annotated[CurrentUser, Depends(require_host)]


# ---- the flow ----


async def declare(session: AsyncSession, user_id: uuid.UUID, dob: date) -> Verification:
    profile = await session.get(Profile, user_id)
    assert profile is not None
    if dob != profile.dob:
        msg = "This must match the date of birth on your account"
        raise ApiError(422, "dob_mismatch", msg, {"dob": msg})
    if profile.verification_status == VerificationStatus.verified:
        raise ApiError(409, "already_verified", "You are already verified.")
    if profile.verification_status == VerificationStatus.pending:
        raise ApiError(409, "already_pending", "Your request is already being reviewed.")
    request = Verification(user_id=user_id, declared_dob=dob)
    session.add(request)
    profile.verification_status = VerificationStatus.pending
    await session.flush()
    return request


async def decide(
    session: AsyncSession,
    admin_id: uuid.UUID,
    verification_id: uuid.UUID,
    *,
    approve: bool,
    reason: str | None,
) -> Verification:
    v = await session.get(Verification, verification_id)
    if v is None:
        raise ApiError(404, "not_found", "Request not found.")
    if v.status != VerificationStatus.pending:
        raise ApiError(409, "already_decided", "This request was already decided.")
    if approve and age_years(v.declared_dob, clock.utcnow().date()) < 18:
        raise ApiError(409, "underage", "The declared date of birth is under 18.")
    profile = await session.get(Profile, v.user_id)
    assert profile is not None
    v.status = VerificationStatus.verified if approve else VerificationStatus.rejected
    v.reviewed_by, v.reviewed_at, v.reason = admin_id, clock.utcnow(), reason
    profile.verification_status = v.status
    await write_audit(
        session, admin_id, "verification.approve" if approve else "verification.reject",
        "user", v.user_id, {"reason": reason},
    )  # fmt: skip
    return v


async def onboard_host(session: AsyncSession, user_id: uuid.UUID, payout_handle: str) -> None:
    account = await session.get(HostAccount, user_id)
    if account is None:
        account = HostAccount(user_id=user_id)
        session.add(account)
    account.payout_handle = payout_handle
    account.agreement_at = account.agreement_at or clock.utcnow()
    profile = await session.get(Profile, user_id)
    assert profile is not None
    profile.is_host = True
    await session.flush()
