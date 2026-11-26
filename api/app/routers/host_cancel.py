import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.schemas.cancel import CancelIn, CancelOut
from app.services import host_cancel
from app.services.verification import HostUser

router = APIRouter(prefix="/host/parties", tags=["host"])


@router.post("/{party_id}/cancel")
async def cancel(
    party_id: uuid.UUID, body: CancelIn, user: HostUser, session: DbSession
) -> CancelOut:
    return await host_cancel.cancel_party(session, user.id, party_id, body.reason.strip())
