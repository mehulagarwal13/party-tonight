import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.schemas.scan_pass import ScanPassCreated, ScanPassIn, ScanPassOut
from app.services import scan_pass
from app.services.verification import HostUser

router = APIRouter(prefix="/host/parties", tags=["host"])


@router.post("/{party_id}/scan-passes", status_code=201)
async def create(
    party_id: uuid.UUID, body: ScanPassIn, user: HostUser, session: DbSession
) -> ScanPassCreated:
    """A link a friend can open to check guests in at the door. The secret is shown once."""
    return await scan_pass.create(session, user.id, party_id, body.label)


@router.get("/{party_id}/scan-passes")
async def listing(party_id: uuid.UUID, user: HostUser, session: DbSession) -> list[ScanPassOut]:
    return await scan_pass.list_for_party(session, user.id, party_id)


@router.delete("/{party_id}/scan-passes/{pass_id}", status_code=204)
async def revoke(
    party_id: uuid.UUID, pass_id: uuid.UUID, user: HostUser, session: DbSession
) -> None:
    await scan_pass.revoke(session, user.id, party_id, pass_id)
