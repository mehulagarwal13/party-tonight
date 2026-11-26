from fastapi import APIRouter

from app.core.db import DbSession
from app.core.security import AuthUser
from app.schemas.dashboard import Dashboard
from app.services import dashboard as service

router = APIRouter(prefix="/host", tags=["host"])


@router.get("/dashboard")
async def host_dashboard(user: AuthUser, session: DbSession) -> Dashboard:
    return await service.dashboard(session, user.id)
