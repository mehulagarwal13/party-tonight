import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.schemas.dashboard import Dashboard
from app.schemas.insights import PartyInsights
from app.services import dashboard as service
from app.services import insights
from app.services.verification import HostUser

router = APIRouter(prefix="/host", tags=["host"])


@router.get("/parties/{party_id}/insights")
async def party_insights(party_id: uuid.UUID, user: HostUser, session: DbSession) -> PartyInsights:
    """Views, saves, questions and bookings for one of my parties."""
    return await insights.insights(session, user.id, party_id)


@router.get("/dashboard")
async def host_dashboard(user: HostUser, session: DbSession) -> Dashboard:
    return await service.dashboard(session, user.id)
