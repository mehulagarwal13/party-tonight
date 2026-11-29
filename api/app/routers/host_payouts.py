from fastapi import APIRouter

from app.core.db import DbSession
from app.schemas.dashboard import HostPayout
from app.services import dashboard as service
from app.services.verification import HostUser

router = APIRouter(prefix="/host", tags=["host"])


@router.get("/payouts")
async def my_payouts(user: HostUser, session: DbSession) -> list[HostPayout]:
    """What was paid, and what is on its way, party by party."""
    return await service.payout_history(session, user.id)
