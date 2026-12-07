import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core import clock
from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser, OptionalUser, require_role
from app.models.enums import Role
from app.schemas.points import (
    AdminPointsIn,
    AdminPointsOut,
    LeaderboardOut,
    MyPointsOut,
    Period,
    RedeemIn,
    RedeemOut,
    RevokeIn,
    Scope,
    SeasonOut,
    VisibilityIn,
    VisibilityOut,
)
from app.services import points, seasons

router = APIRouter(tags=["points"])
_redeems = RateLimiter(limit=20, window=3600)
admin_only = [Depends(require_role(Role.admin))]


@router.get("/leaderboard")
async def leaderboard(
    session: DbSession,
    user: OptionalUser,
    scope: Scope = "all",
    period: Period = "week",
    city: Annotated[str | None, Query(max_length=60)] = None,
) -> LeaderboardOut:
    """The top 50, and where I am if signed in. Shows only username, photo, level and city."""
    return await points.leaderboard(
        session, scope, period, city, user.id if user else None, clock.utcnow()
    )


@router.get("/leaderboard/season")
async def city_season(
    session: DbSession,
    user: OptionalUser,
    city: Annotated[str | None, Query(max_length=60)] = None,
) -> SeasonOut:
    """This month's city season: prizes, when it ends, and last month's winners."""
    return await seasons.season(session, city, user.id if user else None, clock.utcnow())


@router.get("/me/points")
async def my_points(user: AuthUser, session: DbSession) -> MyPointsOut:
    return await points.my_points(session, user.id)


@router.post("/me/points/redeem")
async def redeem(body: RedeemIn, user: AuthUser, session: DbSession) -> RedeemOut:
    _redeems.hit(str(user.id))
    return await points.redeem(session, user.id, body.points)


@router.put("/me/points/visibility")
async def visibility(body: VisibilityIn, user: AuthUser, session: DbSession) -> VisibilityOut:
    return VisibilityOut(hidden=await points.set_hidden(session, user.id, body.hidden))


@router.get("/admin/users/{user_id}/points", dependencies=admin_only)
async def admin_points(user_id: uuid.UUID, session: DbSession) -> AdminPointsOut:
    return await points.admin_view(session, user_id)


@router.post("/admin/users/{user_id}/points", dependencies=admin_only)
async def adjust_points(
    user_id: uuid.UUID, body: AdminPointsIn, admin: AuthUser, session: DbSession
) -> AdminPointsOut:
    return await points.admin_adjust(session, admin.id, user_id, body.points, body.reason)


@router.post("/admin/points/{entry_id}/revoke", dependencies=admin_only)
async def revoke_points(
    entry_id: uuid.UUID, body: RevokeIn, admin: AuthUser, session: DbSession
) -> AdminPointsOut:
    return await points.admin_revoke(session, admin.id, entry_id, body.reason)
