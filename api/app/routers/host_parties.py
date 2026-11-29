import uuid

from fastapi import APIRouter, Response, UploadFile

from app.core.db import DbSession
from app.schemas.party import (
    PartyCreate,
    PartyOut,
    PartyPatch,
    PartySummary,
    PhotoOrderIn,
    SubmitIn,
    SubmitOut,
    TierIn,
    TierPatch,
)
from app.services import parties
from app.services.images import MAX_UPLOAD_BYTES
from app.services.verification import HostUser

router = APIRouter(prefix="/host/parties", tags=["host"])


@router.post("", status_code=201)
async def create_party(data: PartyCreate, user: HostUser, session: DbSession) -> PartyOut:
    return await parties.create_draft(session, user.id, data)


@router.get("")
async def list_my_parties(user: HostUser, session: DbSession) -> list[PartySummary]:
    return await parties.my_parties(session, user.id)


@router.post("/{party_id}/duplicate", status_code=201)
async def duplicate_party(party_id: uuid.UUID, user: HostUser, session: DbSession) -> PartyOut:
    """Start a new draft from one of my parties (details, tickets, address and photos)."""
    return await parties.duplicate(session, user.id, party_id)


@router.get("/{party_id}")
async def get_party(party_id: uuid.UUID, user: HostUser, session: DbSession) -> PartyOut:
    return await parties.to_out(session, await parties._owned(session, user.id, party_id))


@router.patch("/{party_id}")
async def update_party(
    party_id: uuid.UUID, patch: PartyPatch, user: HostUser, session: DbSession
) -> PartyOut:
    return await parties.update_draft(session, user.id, party_id, patch)


@router.delete("/{party_id}", status_code=204)
async def delete_party(party_id: uuid.UUID, user: HostUser, session: DbSession) -> Response:
    await parties.delete_draft(session, user.id, party_id)
    return Response(status_code=204)


@router.post("/{party_id}/tiers", status_code=201)
async def add_tier(
    party_id: uuid.UUID, data: TierIn, user: HostUser, session: DbSession
) -> PartyOut:
    return await parties.add_tier(session, user.id, party_id, data)


@router.patch("/{party_id}/tiers/{tier_id}")
async def update_tier(
    party_id: uuid.UUID, tier_id: uuid.UUID, patch: TierPatch, user: HostUser, session: DbSession
) -> PartyOut:
    return await parties.update_tier(session, user.id, party_id, tier_id, patch)


@router.delete("/{party_id}/tiers/{tier_id}")
async def delete_tier(
    party_id: uuid.UUID, tier_id: uuid.UUID, user: HostUser, session: DbSession
) -> PartyOut:
    return await parties.delete_tier(session, user.id, party_id, tier_id)


@router.post("/{party_id}/photos", status_code=201)
async def add_photo(
    party_id: uuid.UUID, file: UploadFile, user: HostUser, session: DbSession
) -> PartyOut:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    return await parties.add_photo(session, user.id, party_id, data)


@router.delete("/{party_id}/photos/{photo_id}")
async def delete_photo(
    party_id: uuid.UUID, photo_id: uuid.UUID, user: HostUser, session: DbSession
) -> PartyOut:
    return await parties.delete_photo(session, user.id, party_id, photo_id)


@router.patch("/{party_id}/photos/order")
async def reorder_photos(
    party_id: uuid.UUID, body: PhotoOrderIn, user: HostUser, session: DbSession
) -> PartyOut:
    return await parties.reorder_photos(session, user.id, party_id, body.photo_ids)


@router.post("/{party_id}/submit")
async def submit_party(
    party_id: uuid.UUID, body: SubmitIn, user: HostUser, session: DbSession
) -> SubmitOut:
    return await parties.submit(session, user.id, party_id, declarations=body.declarations)
