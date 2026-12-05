import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import BookingStatus, Role
from app.schemas.admin import ReasonIn
from app.schemas.console import (
    AdminBooking,
    AdminReview,
    AdminUserDetail,
    CommissionIn,
    CommissionOut,
    CreditIn,
    Health,
    LedgerRow,
    StrikeIn,
)
from app.services import admin_console as svc

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)

Search = Annotated[str | None, Query(max_length=60)]


@router.get("/bookings")
async def find_bookings(
    session: DbSession,
    q: Search = None,
    status: BookingStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AdminBooking]:
    """Look a booking up by its id, the guest's email or username, or the party's title."""
    return await svc.search_bookings(session, q, status, limit)


@router.get("/users/{user_id}")
async def user_detail(user_id: uuid.UUID, session: DbSession) -> AdminUserDetail:
    return await svc.user_detail(session, user_id)


@router.post("/users/{user_id}/credit")
async def grant_credit(
    user_id: uuid.UUID, body: CreditIn, admin: AuthUser, session: DbSession
) -> dict[str, int]:
    return {
        "credit_paise": await svc.grant_credit(
            session, admin.id, user_id, body.amount_paise, body.reason
        )
    }


@router.post("/users/{user_id}/strike")
async def change_strikes(
    user_id: uuid.UUID, body: StrikeIn, admin: AuthUser, session: DbSession
) -> dict[str, int]:
    strikes = await svc.change_strikes(session, admin.id, user_id, body.change, body.reason)
    return {"strikes": strikes}


@router.put("/hosts/{host_id}/commission")
async def commission_deal(
    host_id: uuid.UUID, body: CommissionIn, admin: AuthUser, session: DbSession
) -> CommissionOut:
    return await svc.set_commission_deal(
        session, admin.id, host_id, body.bps, body.days, body.reason
    )


@router.get("/ledger")
async def ledger(
    session: DbSession,
    days: Annotated[int, Query(ge=1, le=366)] = 30,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[LedgerRow]:
    return await svc.ledger(session, days, limit)


@router.get("/ledger/export")
async def export_ledger(
    admin: AuthUser, session: DbSession, days: Annotated[int, Query(ge=1, le=366)] = 30
) -> Response:
    """CSV of every payment and what went back, for the accountant."""
    return Response(
        await svc.ledger_csv(session, admin.id, days),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="payments.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/reviews")
async def reviews(
    session: DbSession, q: Search = None, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> list[AdminReview]:
    return await svc.list_reviews(session, q, limit)


@router.post("/reviews/{review_id}/delete", status_code=204)
async def delete_review(
    review_id: uuid.UUID, body: ReasonIn, admin: AuthUser, session: DbSession
) -> None:
    await svc.delete_review(session, admin.id, review_id, body.reason)


@router.get("/health")
async def health(session: DbSession) -> Health:
    return await svc.health(session)
