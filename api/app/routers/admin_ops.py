import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.core import clock
from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import ReportStatus, Role
from app.schemas.admin import (
    AdminPayout,
    AdminReport,
    AdminUser,
    AuditRow,
    MarkPaidIn,
    MarkPaidOut,
    ReasonIn,
    RefundAllOut,
    RefundOut,
    ResolveIn,
    RunOut,
    TakedownOut,
)
from app.schemas.metrics import Metrics
from app.services import admin_ops, metrics
from app.services.audit import write_audit
from app.services.payouts import release_due_payouts

# Every route needs the admin role, checked against the database on each request.
router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("/metrics")
async def business_metrics(
    session: DbSession, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> Metrics:
    """The numbers the team runs the business by (admins only)."""
    return await metrics.overview(session, days)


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


@router.get("/payouts/export")
async def export_payouts(admin: AuthUser, session: DbSession) -> Response:
    """CSV of released, unpaid payouts (host, UPI id, amount) for the bank transfer."""
    body = await admin_ops.payouts_to_send(session, admin.id)
    return Response(
        body,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="payouts-to-send.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/payouts/mark-paid")
async def mark_paid(body: MarkPaidIn, admin: AuthUser, session: DbSession) -> MarkPaidOut:
    paid, skipped = await admin_ops.mark_paid(
        session, admin.id, [(i.payout_id, i.reference) for i in body.items]
    )
    return MarkPaidOut(paid=paid, skipped=skipped)


@router.post("/payouts/run")
async def run_payouts(admin: AuthUser, session: DbSession) -> RunOut:
    """Run the payout check now (it also runs every five minutes on its own)."""
    out = await release_due_payouts(session, clock.utcnow())
    await write_audit(session, admin.id, "payouts.run", "payouts", "all", out)
    return RunOut(**out)


@router.post("/payouts/{payout_id}/release", status_code=204)
async def release_payout(
    payout_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> None:
    await admin_ops.release_held_payout(session, admin.id, payout_id, body.reason)


@router.post("/parties/{party_id}/takedown")
async def take_down(
    party_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> TakedownOut:
    return await admin_ops.take_down_party(session, admin.id, party_id, body.reason)


@router.post("/parties/{party_id}/refund-all")
async def refund_all(
    party_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> RefundAllOut:
    return await admin_ops.refund_party_as_admin(session, admin.id, party_id, body.reason)
