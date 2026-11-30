import uuid

from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import Role
from app.routers.promos import to_out
from app.schemas.promo import PromoIn, PromoOut, PromoPatch
from app.services import promotions
from app.services.audit import write_audit

router = APIRouter(
    prefix="/admin/promo-codes", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("")
async def platform_codes(session: DbSession) -> list[PromoOut]:
    return [to_out(r) for r in await promotions.list_codes(session, None)]


@router.post("", status_code=201)
async def make_platform_code(body: PromoIn, admin: AuthUser, session: DbSession) -> PromoOut:
    """A code WE pay for: the host still earns the full price (topped up at payout)."""
    row = await promotions.create_code(
        session, host_id=None, code=body.code, kind=body.kind, value=body.value,
        max_uses=body.max_uses, party_id=body.party_id,
        first_booking_only=body.first_booking_only, expires_at=body.expires_at,
    )  # fmt: skip
    await write_audit(session, admin.id, "promo.create", "promo", str(row.id), {"code": row.code})
    return to_out(row)


@router.patch("/{code_id}")
async def switch_platform_code(
    code_id: uuid.UUID, body: PromoPatch, admin: AuthUser, session: DbSession
) -> PromoOut:
    row = await promotions.set_active(session, code_id, body.active, None)
    await write_audit(
        session, admin.id, "promo.switch", "promo", str(row.id), {"active": body.active}
    )
    return to_out(row)
