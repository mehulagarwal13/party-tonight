from fastapi import APIRouter, Response

from app.core.db import DbSession
from app.services import story

router = APIRouter(tags=["share"])


@router.get("/parties/{slug}/story.png", response_class=Response)
async def story_card(slug: str, session: DbSession) -> Response:
    """A shareable image for Instagram stories. Public, and it never shows the address."""
    png = await story.render_story(session, slug)
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=300"})
