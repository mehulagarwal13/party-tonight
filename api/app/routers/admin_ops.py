import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core import clock
from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import ReportStatus, Role
from app.schemas.admin import (
    AdminPayout,
    AdminReport,
    AdminUser,
    AuditRow,
    ReasonIn,
    RefundOut,
    ResolveIn,
    RunOut,
)
from app.services import admin_ops
from app.services.audit import write_audit
from app.services.payouts import release_due_payouts

# Every route needs the admin role, checked against the database on each request.
router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("/users")
async def users(
    session: DbSession,
    q: Annotated[str | None, Query(max_length=60)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AdminUser]:
    return await admin_ops.search_users(session, q, limit)


@router.post("/users/{user_id}/suspend", status_code=204)
async def suspend(user_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession) -> None:
    await admin_ops.set_suspended(session, admin.id, user_id, suspend=True, reason=body.reason)


@router.post("/users/{user_id}/unsuspend", status_code=204)
async def unsuspend(
    user_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> None:
    await admin_ops.set_suspended(session, admin.id, user_id, suspend=False, reason=body.reason)


@router.get("/audit")
async def audit(
    session: DbSession,
    action: Annotated[str | None, Query(max_length=60)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[AuditRow]:
    return await admin_ops.audit_log(session, action, limit)


@router.get("/reports")
async def reports(session: DbSession, status: ReportStatus | None = None) -> list[AdminReport]:
    return await admin_ops.list_reports(session, status)


@router.post("/reports/{report_id}/resolve", status_code=204)
async def resolve(
    report_id: uuid.UUID, body: ResolveIn, admin: AuthUser, session: DbSession
) -> None:
    await admin_ops.resolve_report(session, admin.id, report_id, body.outcome, body.notes.strip())


@router.post("/bookings/{booking_id}/refund")
async def refund(
    booking_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> RefundOut:
    return await admin_ops.refund_booking_as_admin(session, admin.id, booking_id, body.reason)


@router.get("/payouts")
async def payouts(session: DbSession) -> list[AdminPayout]:
    return await admin_ops.list_payouts(session)


@router.post("/payouts/run")
async def run_payouts(admin: AuthUser, session: DbSession) -> RunOut:
    """Run the payout check now (it also runs every five minutes on its own)."""
    out = await release_due_payouts(session, clock.utcnow())
    await write_audit(session, admin.id, "payouts.run", "payouts", "all", out)
    return RunOut(**out)
