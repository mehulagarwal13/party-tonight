from fastapi import APIRouter

from app.core.db import DbSession
from app.schemas.dashboard import Dashboard
from app.services import dashboard as service
from app.services.verification import HostUser

router = APIRouter(prefix="/host", tags=["host"])


@router.get("/dashboard")
async def host_dashboard(user: HostUser, session: DbSession) -> Dashboard:
    return await service.dashboard(session, user.id)
