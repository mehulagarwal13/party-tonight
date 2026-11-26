import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.security import AuthUser
from app.schemas.reviews import ReviewableGuest, ReviewIn, ReviewOut
from app.services import reviews
from app.services.verification import HostUser

router = APIRouter(tags=["reviews"])


@router.post("/reviews", status_code=201)
async def create_review(body: ReviewIn, user: AuthUser, session: DbSession) -> ReviewOut:
    return await reviews.create_review(session, user.id, body)


@router.get("/host/parties/{party_id}/reviewable-guests")
async def reviewable_guests(
    party_id: uuid.UUID, user: HostUser, session: DbSession
) -> list[ReviewableGuest]:
    return await reviews.reviewable_guests(session, user.id, party_id)
