import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.core import clock
from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import Role, VerificationStatus
from app.models.profile import Profile
from app.models.user import User
from app.models.verification import Verification
from app.schemas.trust import DecisionIn, PendingVerification, VerificationOut
from app.services import verification
from app.services.profiles import photo_url

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("/verifications")
async def pending(session: DbSession) -> list[PendingVerification]:
    rows = await session.execute(
        select(Verification, Profile, User)
        .join(Profile, Profile.user_id == Verification.user_id)
        .join(User, User.id == Verification.user_id)
        .where(Verification.status == VerificationStatus.pending)
        .order_by(Verification.created_at)
        .limit(200)
    )
    now = clock.utcnow()
    return [
        PendingVerification(
            id=v.id,
            username=p.username,
            full_name=p.full_name,
            declared_dob=v.declared_dob,
            requested_at=v.created_at,
            id_type=v.id_type,
            id_last4=v.id_last4,
            challenge=v.challenge,
            id_photo=bool(v.id_photo_key),
            selfie=bool(v.selfie_key),
            phone_verified=u.phone_verified_at is not None,
            account_age_days=max(0, (now - u.created_at).days),
            method=v.method,
            face_score=v.face_score,
            profile_photo_url=photo_url(p),
            flags=await verification.review_flags(session, v),
        )
        for v, p, u in rows.all()
    ]


@router.get("/verifications/{verification_id}/{kind}")
async def evidence(
    verification_id: uuid.UUID,
    kind: Literal["id-photo", "selfie"],
    user: AuthUser,
    session: DbSession,
) -> Response:
    data = await verification.evidence_bytes(
        session, user.id, verification_id, "id" if kind == "id-photo" else "selfie"
    )
    return Response(data, media_type="image/webp", headers={"Cache-Control": "no-store"})


@router.post("/verifications/{verification_id}/approve")
async def approve(
    verification_id: uuid.UUID, user: AuthUser, session: DbSession
) -> VerificationOut:
    v = await verification.decide(session, user.id, verification_id, approve=True, reason=None)
    return VerificationOut(status=v.status)


@router.post("/verifications/{verification_id}/reject")
async def reject(
    verification_id: uuid.UUID, body: DecisionIn, user: AuthUser, session: DbSession
) -> VerificationOut:
    if len(body.reason.strip()) < 5:
        from app.core.errors import ApiError

        raise ApiError(
            422,
            "validation_error",
            "Give a reason of at least 5 characters.",
            {"reason": "Required"},
        )
    v = await verification.decide(
        session, user.id, verification_id, approve=False, reason=body.reason.strip()
    )
    return VerificationOut(status=v.status, reason=v.reason)
