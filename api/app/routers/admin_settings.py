from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import Role
from app.schemas.settings import SettingsOut, SettingsPatch
from app.services import settings
from app.services.audit import write_audit

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


async def _current(session: DbSession) -> SettingsOut:
    return SettingsOut(
        **vars(await settings.get_rates(session)),
        payout_mode=await settings.get_payout_mode(session),  # type: ignore[arg-type]
        auto_payout_max_paise=await settings.get_int(session, "auto_payout_max_paise"),
        tds_bps=await settings.get_int(session, "tds_bps"),
        superhost_commission_bps=await settings.get_int(session, "superhost_commission_bps"),
    )


@router.get("/settings")
async def read_settings(session: DbSession) -> SettingsOut:
    return await _current(session)


@router.patch("/settings")
async def patch_settings(body: SettingsPatch, admin: AuthUser, session: DbSession) -> SettingsOut:
    """Change the platform fee, host commission or how hosts are paid. Fees affect new bookings
    only: a booking keeps the rates it was priced with."""
    changes = body.model_dump(exclude_none=True)
    for key, value in changes.items():
        if key == "payout_mode":
            await settings.set_payout_mode(session, value)
        else:
            await settings.set_int(session, key, value)
    if changes:
        await write_audit(session, admin.id, "settings.update", "settings", "platform", changes)
    return await _current(session)
