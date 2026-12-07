import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.security import AuthUser
from app.schemas.blocks import BlockedPerson
from app.services import follows

router = APIRouter(tags=["follows"])


@router.get("/me/following")
async def my_following(user: AuthUser, session: DbSession) -> list[BlockedPerson]:
    return await follows.following(session, user.id)


@router.put("/me/following/{username}", status_code=204)
async def follow(username: str, user: AuthUser, session: DbSession) -> None:
    await follows.follow(session, user.id, username)


@router.delete("/me/following/{username}", status_code=204)
async def unfollow(username: str, user: AuthUser, session: DbSession) -> None:
    await follows.unfollow(session, user.id, username)


@router.get("/parties/{party_id}/friends")
async def friends_going(
    party_id: uuid.UUID, user: AuthUser, session: DbSession
) -> list[BlockedPerson]:
    """Friends (people who follow each other) going to this party, if they share it."""
    return await follows.friends_going(session, party_id, user.id)
