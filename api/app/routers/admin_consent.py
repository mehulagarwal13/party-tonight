import uuid

from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import Role
from app.schemas.consent import AdminConsentOut
from app.services import consent
from app.services.audit import write_audit

router = APIRouter(
    prefix="/admin/consents", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("")
async def find_consents(
    admin: AuthUser,
    session: DbSession,
    user: str | None = None,
    party: uuid.UUID | None = None,
    booking: uuid.UUID | None = None,
) -> list[AdminConsentOut]:
    """Signed agreements with the stored text, hash, IP and browser. Every look is audited."""
    rows = await consent.lookup(session, user, party, booking)
    await write_audit(
        session, admin.id, "consent.lookup", "consent", user or party or booking or "",
        {"user": user, "party": str(party or ""), "booking": str(booking or ""), "rows": len(rows)},
    )  # fmt: skip
    return [AdminConsentOut(**r) for r in rows]  # type: ignore[arg-type]
