from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.security import require_role
from app.models.enums import Role
from app.schemas.settings import SettingsOut, SettingsPatch
from app.services import settings

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("/settings")
async def read_settings(session: DbSession) -> SettingsOut:
    rates = await settings.get_rates(session)
    return SettingsOut(**vars(rates))


@router.patch("/settings")
async def patch_settings(body: SettingsPatch, session: DbSession) -> SettingsOut:
    """Change the platform fee or host commission. Affects new bookings only: a booking keeps
    the rates it was priced with."""
    for key, value in body.model_dump(exclude_none=True).items():
        await settings.set_int(session, key, value)
    rates = await settings.get_rates(session)
    return SettingsOut(**vars(rates))
