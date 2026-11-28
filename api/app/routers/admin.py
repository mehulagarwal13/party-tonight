import uuid

from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.security import AuthUser, require_role
from app.models.enums import Role
from app.models.party import Party
from app.schemas.party import AdminPartyRow, PartyOut, RejectIn
from app.services import parties

# Every route here needs the admin role (checked against the database on each request).
router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("/parties")
async def review_queue(session: DbSession) -> list[AdminPartyRow]:
    return await parties.review_queue(session)


@router.get("/parties/{party_id}")
async def look_at(party_id: uuid.UUID, session: DbSession) -> PartyOut:
    """Everything a reviewer needs to judge a listing: photos, text, address, prices."""
    party = await session.get(Party, party_id)
    if party is None:
        raise ApiError(404, "not_found", "Listing not found.")
    return await parties.to_out(session, party)


@router.post("/parties/{party_id}/approve")
async def approve(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> PartyOut:
    return await parties.decide(session, user.id, party_id, approve=True)


@router.post("/parties/{party_id}/reject")
async def reject(
    party_id: uuid.UUID, body: RejectIn, user: AuthUser, session: DbSession
) -> PartyOut:
    return await parties.decide(session, user.id, party_id, approve=False, reason=body.reason)
