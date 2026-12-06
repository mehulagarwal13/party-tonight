import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import PayoutStatus, Role
from app.schemas.admin import ReasonIn
from app.schemas.finance import FinancePayout, FinanceSummary
from app.services import admin_finance

# Every route needs the admin role, checked against the database on each request.
router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


@router.get("/finance/summary")
async def finance_summary(session: DbSession) -> FinanceSummary:
    """Where every rupee is: collected, refunded, held, owed, sent, ours, withheld, and whether
    the books reconcile to zero."""
    return await admin_finance.summary(session)


@router.get("/finance/payouts")
async def finance_payouts(
    session: DbSession,
    status: PayoutStatus | None = None,
    awaiting_approval: Annotated[bool, Query()] = False,
) -> list[FinancePayout]:
    return await admin_finance.payouts(session, status, awaiting_approval)


@router.post("/payouts/{payout_id}/retry", status_code=204)
async def retry_payout(
    payout_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> None:
    await admin_finance.retry(session, admin.id, payout_id, body.reason)


@router.post("/payouts/{payout_id}/approve", status_code=204)
async def approve_payout(
    payout_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> None:
    await admin_finance.approve(session, admin.id, payout_id, body.reason)
