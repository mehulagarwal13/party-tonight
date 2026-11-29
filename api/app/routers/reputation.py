from typing import Annotated

from fastapi import APIRouter, Query

from app.core.db import DbSession
from app.schemas.reputation import ReviewsOut
from app.services import reputation

router = APIRouter(tags=["reputation"])


@router.get("/u/{username}/reviews")
async def reviews(
    username: str,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=30)] = 10,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
) -> ReviewsOut:
    """What people said about this person, newest first. Authors show as first name and photo."""
    return await reputation.list_reviews(session, username, limit, cursor)
