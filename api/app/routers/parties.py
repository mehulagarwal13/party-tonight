import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser, OptionalUser
from app.core.timewin import When
from app.models.enums import AlcoholPolicy
from app.schemas.bookings import AttendeesOut
from app.schemas.discover import FeedPage, PartyPublic
from app.services import discover, guest_bookings, insights
from app.services.vibes import VIBES

router = APIRouter(tags=["discover"])
_views = RateLimiter(limit=20, window=3600)  # per visitor and party


@router.get("/vibes")
async def vibes() -> list[str]:
    return VIBES


@router.get("/parties")
async def feed(
    session: DbSession,
    viewer: OptionalUser,
    when: Annotated[list[When] | None, Query(max_length=3)] = None,
    area: Annotated[str | None, Query(max_length=60)] = None,
    vibe: Annotated[list[str] | None, Query(max_length=12)] = None,
    max_price: Annotated[int | None, Query(ge=0, description="paise")] = None,
    size: Annotated[list[discover.Size] | None, Query(max_length=3)] = None,
    alcohol: Annotated[list[AlcoholPolicy] | None, Query(max_length=4)] = None,
    price: Annotated[list[discover.PriceBand] | None, Query(max_length=4)] = None,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    q: Annotated[str | None, Query(max_length=80, description="words to find")] = None,
    on: Annotated[
        date | None, Query(description="one calendar day", ge=date(2020, 1, 1), le=date(2100, 1, 1))
    ] = None,
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lng: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_km: Annotated[int, Query(ge=1, le=100)] = 10,
    superhost: bool = False,
) -> FeedPage:
    if (lat is None) != (lng is None):
        raise ApiError(422, "validation_error", "Give both lat and lng.", {"lat": "Needs lng"})
    return await discover.feed(
        session, when=when, area=area, vibe=vibe, max_price=max_price,
        size=size, alcohol=alcohol, cursor=cursor, limit=limit,
        viewer_id=viewer.id if viewer else None, q_text=q, on=on, price=price, superhost=superhost,
        near=(lat, lng, radius_km) if lat is not None and lng is not None else None,
    )  # fmt: skip


@router.post("/parties/{slug}/view", status_code=204)
async def count_view(slug: str, request: Request, session: DbSession) -> None:
    """The party page was opened. Only a count is kept, and it is limited per visitor."""
    _views.hit(f"{request.client.host if request.client else 'unknown'}:{slug}")
    await insights.count_view(session, slug)


@router.get("/parties/{slug}")
async def party(slug: str, session: DbSession) -> PartyPublic:
    return await discover.party_public(session, slug)


@router.get("/parties/{party_id}/attendees")
async def attendees(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> AttendeesOut:
    """Who is going: first name, photo, age range and interests only (signed-in people only)."""
    return await guest_bookings.attendees(session, party_id, viewer_id=user.id)
