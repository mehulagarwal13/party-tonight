"""Trust gates and the verification flow. OWNER: platform dev (dev-a), S7.

Verified means: an admin compared the person's ID photo and selfie with their account, their phone
number is confirmed, and they are 18 or older. The photos are deleted when the request is decided;
we keep the result and a one-way fingerprint of the ID number.
"""

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import date
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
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
from app.services.images import clean_image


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


_ID_FORMATS = {
    "aadhaar": r"\d{12}",
    "pan": r"[A-Z]{5}\d{4}[A-Z]",
    "passport": r"[A-Z]\d{7}",
    "driving_licence": r"[A-Z0-9]{8,20}",
    "voter_id": r"[A-Z0-9]{8,20}",
}


def id_fingerprint(id_type: str, number: str) -> str:
    """A one-way, keyed fingerprint of an ID number. We never store the number itself, but two
    accounts using the same ID produce the same fingerprint."""
    clean = re.sub(r"[^A-Za-z0-9]", "", number).upper()
    if not re.fullmatch(_ID_FORMATS[id_type], clean):
        msg = "That does not look like a valid ID number"
        raise ApiError(422, "validation_error", msg, {"id_number": msg})
    key = get_settings().id_hash_secret.encode()
    return hmac.new(key, f"{id_type}:{clean}".encode(), hashlib.sha256).hexdigest()


async def _id_conflict(session: AsyncSession, user_id: uuid.UUID, id_hash: str) -> str | None:
    """'verified' when another account already verified with this ID, 'banned' when a suspended
    account used it, else None."""
    # Only an ID an admin APPROVED counts: merely typing someone's number into a request (a
    # squatter, or a suspended person) must not block or ban the real owner.
    others = (
        (
            await session.execute(
                select(Profile.status)
                .join(Verification, Verification.user_id == Profile.user_id)
                .where(
                    Verification.id_hash == id_hash,
                    Verification.user_id != user_id,
                    Verification.status == VerificationStatus.verified,
                )
            )
        )
        .scalars()
        .all()
    )
    if any(p == ProfileStatus.suspended for p in others):
        return "banned"
    if others:
        return "verified"
    return None


async def declare(
    session: AsyncSession,
    user_id: uuid.UUID,
    dob: date,
    id_type: str | None = None,
    id_number: str | None = None,
) -> Verification:
    profile = await session.get(Profile, user_id)
    assert profile is not None
    if dob != profile.dob:
        msg = "This must match the date of birth on your account"
        raise ApiError(422, "dob_mismatch", msg, {"dob": msg})
    if profile.verification_status == VerificationStatus.verified:
        raise ApiError(409, "already_verified", "You are already verified.")
    if profile.verification_status == VerificationStatus.pending:
        raise ApiError(409, "already_pending", "Your request is already being reviewed.")
    id_hash = None
    if get_settings().verification_method == "face" and (id_type or id_number):
        msg = "We do not collect ID numbers: verify with your face instead"
        raise ApiError(422, "id_not_collected", msg, {"id_number": msg})
    if get_settings().verification_method == "id" and (
        get_settings().require_id_evidence or id_type or id_number
    ):
        if not id_type or not id_number:
            msg = "Choose an ID and enter its number"
            raise ApiError(422, "validation_error", msg, {"id_number": msg})
        id_hash = id_fingerprint(id_type, id_number)
        conflict = await _id_conflict(session, user_id, id_hash)
        if conflict == "banned":  # same words for every reason: do not teach evaders what worked
            raise ApiError(403, "id_not_accepted", "We could not accept this ID.")
        if conflict == "verified":
            raise ApiError(409, "id_in_use", "This ID is already linked to another account.")
    request = Verification(
        user_id=user_id,
        declared_dob=dob,
        id_type=id_type,
        id_hash=id_hash,
        id_last4=re.sub(r"[^A-Za-z0-9]", "", id_number or "")[-4:].upper() or None,
        challenge=f"{secrets.randbelow(10**6):06d}",
    )
    session.add(request)
    profile.verification_status = VerificationStatus.pending
    await session.flush()
    return request


async def attach_evidence(
    session: AsyncSession, user_id: uuid.UUID, kind: str, data: bytes
) -> Verification:
    """Save the ID photo or the selfie for the person's open request. Private storage only."""
    v = await session.scalar(
        select(Verification)
        .where(Verification.user_id == user_id, Verification.status == VerificationStatus.pending)
        .order_by(Verification.created_at.desc())
        .limit(1)
    )
    if v is None:
        raise ApiError(409, "no_request", "Start your verification first.")
    image = await clean_image(data, max_side=1600)
    key = f"kyc/{v.id}/{kind}.webp"
    await get_storage().save(key, image, private=True)
    if kind == "id":
        v.id_photo_key = key
    else:
        v.selfie_key = key
    await session.flush()
    return v


async def evidence_bytes(
    session: AsyncSession, admin_id: uuid.UUID, verification_id: uuid.UUID, kind: str
) -> bytes:
    """An admin looks at one photo. Every look is written to the audit log."""
    v = await session.get(Verification, verification_id)
    key = None if v is None else (v.id_photo_key if kind == "id" else v.selfie_key)
    if v is None or key is None:
        raise ApiError(404, "not_found", "No photo.")
    data = await get_storage().read(key, private=True)
    await write_audit(
        session, admin_id, "verification.view_evidence", "user", v.user_id, {"photo": kind}
    )
    return data


async def delete_evidence(v: Verification) -> None:
    storage = get_storage()
    for key in (v.id_photo_key, v.selfie_key):
        if key:
            await storage.delete(key, private=True)
    v.id_photo_key = v.selfie_key = None


async def review_flags(session: AsyncSession, v: Verification) -> list[str]:
    """Things a reviewer should look at harder before approving."""
    flags: list[str] = []
    if v.review_notes:
        flags.append(v.review_notes)
    if v.id_hash:
        conflict = await _id_conflict(session, v.user_id, v.id_hash)
        if conflict == "banned":
            flags.append("This ID was used by a suspended account")
        elif conflict == "verified":
            flags.append("This ID already verified another account")
        same = await session.scalar(
            select(func.count())
            .select_from(Verification)
            .where(
                Verification.id_hash == v.id_hash,
                Verification.user_id != v.user_id,
                Verification.status == VerificationStatus.pending,
            )
        )
        if same:
            flags.append("The same ID is in another waiting request")
    return flags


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
        if v.method == "face" and not v.selfie_key:
            raise ApiError(409, "no_evidence", "There is no selfie to look at.")
        if (
            v.method != "face"
            and get_settings().require_id_evidence
            and not (v.id_photo_key and v.selfie_key)
        ):
            raise ApiError(409, "no_evidence", "The ID photo and the selfie are both needed.")
        if v.id_hash and await _id_conflict(session, v.user_id, v.id_hash):
            raise ApiError(409, "duplicate_identity", "This ID is linked to another account.")
    profile = await session.get(Profile, v.user_id)
    assert profile is not None
    v.status = VerificationStatus.verified if approve else VerificationStatus.rejected
    v.reviewed_by, v.reviewed_at, v.reason = admin_id, clock.utcnow(), reason
    profile.verification_status = v.status
    keys = (v.id_photo_key, v.selfie_key)
    v.id_photo_key = v.selfie_key = None  # decided: the photos are not kept
    if not approve:
        v.face_embedding = None  # a face signature is kept only for verified people
    try:
        async with session.begin_nested():
            await session.flush()
    except IntegrityError as exc:  # a parallel approval of the same ID won
        raise ApiError(409, "duplicate_identity", "This ID is linked to another account.") from exc
    for key in keys:  # only now, so a rolled-back decision never leaves a key pointing at nothing
        if key:
            await get_storage().delete(key, private=True)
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
