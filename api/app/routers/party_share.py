from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.services import story

router = APIRouter(tags=["share"])
_by_ip = RateLimiter(limit=30, window=60)  # each image is rendered on demand


@router.get("/parties/{slug}/story.png", response_class=Response)
async def story_card(
    slug: str,
    request: Request,
    session: DbSession,
    style: Annotated[story.StoryStyle, Query()] = "classic",
) -> Response:
    """A shareable image for Instagram stories. Public, and it never shows the address."""
    _by_ip.hit(request.client.host if request.client else "unknown")
    png = await story.render_story(session, slug, style)
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=300"})
