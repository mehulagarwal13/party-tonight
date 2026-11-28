from fastapi import APIRouter, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.db import DbSession
from app.core.errors import error_response
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.models.enums import VerificationStatus
from app.models.profile import Profile
from app.models.user import User
from app.models.verification import Verification
from app.schemas.trust import (
    DeclareIn,
    OnboardIn,
    OtpRequestIn,
    OtpVerifyIn,
    VerificationOut,
)
from app.services import phone, verification
from app.services.images import MAX_UPLOAD_BYTES
from app.services.verification import VerifiedUser

router = APIRouter(tags=["trust"])
_otp_per_user = RateLimiter(limit=10, window=3600)
_otp_checks_per_user = RateLimiter(limit=30, window=3600)


async def _status(session: DbSession, user_id) -> VerificationOut:  # type: ignore[no-untyped-def]
    profile = await session.get(Profile, user_id)
    user = await session.get(User, user_id)
    assert profile is not None and user is not None
    last = (
        await session.scalars(
            select(Verification)
            .where(Verification.user_id == user_id)
            .order_by(Verification.created_at.desc())
            .limit(1)
        )
    ).first()
    reason = last.reason if last and last.status == VerificationStatus.rejected else None
    open_request = last if last and last.status == VerificationStatus.pending else None
    return VerificationOut(
        status=profile.verification_status,
        reason=reason,
        phone_verified=user.phone_verified_at is not None,
        challenge=open_request.challenge if open_request else None,
        id_photo=bool(open_request and open_request.id_photo_key),
        selfie=bool(open_request and open_request.selfie_key),
    )


@router.post("/verification/declare", status_code=201)
async def declare(body: DeclareIn, user: AuthUser, session: DbSession) -> VerificationOut:
    await verification.declare(session, user.id, body.dob, body.id_type, body.id_number)
    return await _status(session, user.id)


@router.put("/verification/id-photo")
async def upload_id_photo(file: UploadFile, user: AuthUser, session: DbSession) -> VerificationOut:
    await verification.attach_evidence(
        session, user.id, "id", await file.read(MAX_UPLOAD_BYTES + 1)
    )
    return await _status(session, user.id)


@router.put("/verification/selfie")
async def upload_selfie(file: UploadFile, user: AuthUser, session: DbSession) -> VerificationOut:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    await verification.attach_evidence(session, user.id, "selfie", data)
    return await _status(session, user.id)


@router.get("/verification/status")
async def status(user: AuthUser, session: DbSession) -> VerificationOut:
    return await _status(session, user.id)


@router.post("/auth/otp/request", status_code=204)
async def otp_request(body: OtpRequestIn, user: AuthUser, session: DbSession) -> None:
    _otp_per_user.hit(str(user.id))
    await phone.request_code(session, user.id, body.phone)


@router.post("/auth/otp/verify", response_model=VerificationOut)
async def otp_verify(
    body: OtpVerifyIn, request: Request, user: AuthUser, session: DbSession
) -> VerificationOut | JSONResponse:
    _otp_checks_per_user.hit(str(user.id))
    outcome = await phone.check_code(session, user.id, body.phone, body.code)
    if outcome != "ok":  # returned, not raised, so a wrong guess is still counted
        status_code, code, message = {
            "bad_code": (400, "invalid_code", "That code is not right."),
            "expired": (400, "code_expired", "That code has expired. Ask for a new one."),
            "locked": (429, "too_many_attempts", "Too many wrong codes. Ask for a new one."),
            "none": (400, "invalid_code", "Ask for a code first."),
        }[outcome]
        return error_response(request, status_code, code, message)
    return await _status(session, user.id)


@router.post("/host/onboard", status_code=201)
async def onboard(body: OnboardIn, user: VerifiedUser, session: DbSession) -> VerificationOut:
    await verification.onboard_host(session, user.id, body.payout_handle)
    return await _status(session, user.id)
