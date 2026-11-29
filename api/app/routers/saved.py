import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.security import AuthUser
from app.schemas.discover import FeedPage
from app.services import saved

router = APIRouter(prefix="/me/saved", tags=["saved"])


@router.get("")
async def my_saved(user: AuthUser, session: DbSession) -> FeedPage:
    return await saved.saved_parties(session, user.id)


@router.get("/ids")
async def my_saved_ids(user: AuthUser, session: DbSession) -> list[uuid.UUID]:
    """Just the ids, so every card on screen can show whether it is saved."""
    return await saved.ids(session, user.id)


@router.put("/{party_id}", status_code=204)
async def save(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> None:
    await saved.save(session, user.id, party_id)


@router.delete("/{party_id}", status_code=204)
async def unsave(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> None:
    await saved.unsave(session, user.id, party_id)
