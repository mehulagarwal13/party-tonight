from fastapi import APIRouter, Request

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.schemas.reviews import ReportIn, ReportOut
from app.services import reviews

router = APIRouter(tags=["reports"])
_limit = RateLimiter(limit=10, window=3600)  # per person, so reports cannot be used to spam


@router.post("/reports", status_code=201)
async def create_report(
    body: ReportIn, request: Request, user: AuthUser, session: DbSession
) -> ReportOut:
    _limit.hit(str(user.id))
    return await reviews.create_report(session, user.id, body)
