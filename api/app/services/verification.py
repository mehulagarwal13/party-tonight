"""Trust gates and the admin side of verification. OWNER: platform dev (dev-a), S7.

Verified means: the person's face matched their profile picture (services/face_verify.py, or an
admin looked when the machine was unsure), their phone number is confirmed, they gave a confirmed
email, and their declared date of birth makes them 18 or older. No ID number is ever collected.
Photos waiting for review are deleted the moment a request is decided.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.security import CurrentUser, get_current_user
from app.models.enums import ProfileStatus, VerificationStatus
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
            select(
                Profile.verification_status,
                Profile.dob,
                User.phone_verified_at,
                User.email_verified_at,
            )
            .join(User, User.id == Profile.user_id)
            .where(Profile.user_id == user.id)
        )
    ).one()
    status, dob, phone_at, email_at = row
    age_gate(dob, 18, clock.utcnow().date())
    missing = {}
    if get_settings().require_email_verification and email_at is None:
        missing["email"] = "Confirm your email address"
    if status != VerificationStatus.verified:
        missing["identity"] = "Verify your face"
    if phone_at is None:
        missing["phone"] = "Confirm your phone number"
    if missing:
        raise ApiError(
            403,
            "not_verified",
            "Confirm your email, verify your face and confirm your phone number to continue.",
            missing,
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


async def evidence_bytes(
    session: AsyncSession, admin_id: uuid.UUID, verification_id: uuid.UUID
) -> bytes:
    """An admin looks at the live selfie waiting for review. Every look is audited."""
    v = await session.get(Verification, verification_id)
    if v is None or v.selfie_key is None:
        raise ApiError(404, "not_found", "No photo.")
    data = await get_storage().read(v.selfie_key, private=True)
    await write_audit(
        session, admin_id, "verification.view_evidence", "user", v.user_id, {"photo": "selfie"}
    )
    return data


async def delete_evidence(v: Verification) -> None:
    if v.selfie_key:
        await get_storage().delete(v.selfie_key, private=True)
    v.selfie_key = None


async def review_flags(session: AsyncSession, v: Verification) -> list[str]:
    """Things a reviewer should look at harder before approving (why the machine was unsure)."""
    return [v.review_notes] if v.review_notes else []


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
    if approve:
        if age_years(v.declared_dob, clock.utcnow().date()) < 18:
            raise ApiError(409, "underage", "The declared date of birth is under 18.")
        if not v.selfie_key:
            raise ApiError(409, "no_evidence", "There is no selfie to look at.")
    profile = await session.get(Profile, v.user_id)
    assert profile is not None
    v.status = VerificationStatus.verified if approve else VerificationStatus.rejected
    v.reviewed_by, v.reviewed_at, v.reason = admin_id, clock.utcnow(), reason
    profile.verification_status = v.status
    selfie = v.selfie_key
    v.selfie_key = None  # decided: the photo is not kept
    if not approve:
        v.face_embedding = None  # a face signature is kept only for verified people
    await session.flush()
    if selfie:  # only now, so a rolled-back decision never leaves a key pointing at nothing
        await get_storage().delete(selfie, private=True)
    await write_audit(
        session, admin_id, "verification.approve" if approve else "verification.reject",
        "user", v.user_id, {"reason": reason},
    )  # fmt: skip
    return v


async def onboard_host(session: AsyncSession, user_id: uuid.UUID, payout_handle: str) -> None:
    handle = payout_handle.lower()
    taken_by_banned = await session.scalar(
        select(func.count())
        .select_from(HostAccount)
        .join(Profile, Profile.user_id == HostAccount.user_id)
        .where(
            func.lower(HostAccount.payout_handle) == handle,
            HostAccount.user_id != user_id,
            Profile.status == ProfileStatus.suspended,
        )
    )
    if taken_by_banned:
        raise ApiError(403, "handle_not_accepted", "We could not accept this payout account.")
    account = await session.get(HostAccount, user_id)
    if account is None:
        account = HostAccount(user_id=user_id)
        session.add(account)
    elif account.payout_handle and account.payout_handle.lower() != handle:
        account.payout_handle_changed_at = clock.utcnow()  # payouts pause for a week
    account.payout_handle = payout_handle
    account.agreement_at = account.agreement_at or clock.utcnow()
    profile = await session.get(Profile, user_id)
    assert profile is not None
    profile.is_host = True
    await session.flush()
