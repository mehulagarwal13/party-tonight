from typing import Annotated

from fastapi import APIRouter, Query

from app.core.db import DbSession
from app.core.timewin import When
from app.models.enums import AlcoholPolicy
from app.schemas.discover import FeedPage, PartyPublic
from app.services import discover
from app.services.vibes import VIBES

router = APIRouter(tags=["discover"])


@router.get("/vibes")
async def vibes() -> list[str]:
    return VIBES


@router.get("/parties")
async def feed(
    session: DbSession,
    when: When | None = None,
    area: Annotated[str | None, Query(max_length=60)] = None,
    vibe: Annotated[str | None, Query(max_length=30)] = None,
    max_price: Annotated[int | None, Query(ge=0, description="paise")] = None,
    size: discover.Size | None = None,
    alcohol: AlcoholPolicy | None = None,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> FeedPage:
    return await discover.feed(
        session, when=when, area=area, vibe=vibe, max_price=max_price,
        size=size, alcohol=alcohol, cursor=cursor, limit=limit,
    )  # fmt: skip


@router.get("/parties/{slug}")
async def party(slug: str, session: DbSession) -> PartyPublic:
    return await discover.party_public(session, slug)
