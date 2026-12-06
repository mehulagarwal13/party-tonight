from fastapi import APIRouter

from app.core.db import DbSession
from app.schemas.host_home import HostHome
from app.services import host_home as service
from app.services.verification import HostUser

router = APIRouter(prefix="/host", tags=["host"])


@router.get("/home")
async def host_home(user: HostUser, session: DbSession) -> HostHome:
    """Money, the last parties and what needs doing now, for the host's home screen."""
    return await service.host_home(session, user.id)
