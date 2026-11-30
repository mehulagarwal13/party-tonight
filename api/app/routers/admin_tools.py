import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core import clock
from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import DisputeStatus, PartyStatus, Role, SupportStatus
from app.models.profile import Profile
from app.routers.support import _out as ticket_out
from app.schemas.ops import (
    BulkListingsIn,
    BulkReportsIn,
    BulkResult,
    DisputeIn,
    DisputeOut,
    DisputeResolveIn,
    FlagIn,
    FlagOut,
    FunnelOut,
    PartyHit,
    SupportInboxRow,
    SupportMessageOut,
    SupportReplyIn,
    SupportTicketOut,
)
from app.services import admin_bulk, disputes, flags, funnel, support
from app.services.audit import write_audit

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


# ---- find things, do many at once ----


@router.get("/parties-search")
async def find_parties(
    session: DbSession,
    q: Annotated[str | None, Query(max_length=60)] = None,
    status: PartyStatus | None = None,
) -> list[PartyHit]:
    return await admin_bulk.search_parties(session, q, status)


@router.post("/parties/bulk")
async def decide_many(body: BulkListingsIn, admin: AuthUser, session: DbSession) -> BulkResult:
    return await admin_bulk.bulk_listings(session, admin.id, body.ids, body.action, body.reason)


@router.post("/reports/bulk-dismiss")
async def dismiss_many(body: BulkReportsIn, admin: AuthUser, session: DbSession) -> BulkResult:
    return await admin_bulk.bulk_reports(session, admin.id, body.ids, body.note)


# ---- chargebacks ----


def _dispute(d, title: str) -> DisputeOut:  # type: ignore[no-untyped-def]
    return DisputeOut(
        id=d.id, booking_id=d.booking_id, party_title=title, amount_paise=d.amount_paise,
        reason=d.reason, status=d.status, respond_by=d.respond_by, note=d.note,
        created_at=d.created_at, resolved_at=d.resolved_at,
        from_gateway=d.gateway_dispute_id is not None,
    )  # fmt: skip


@router.get("/disputes")
async def list_disputes(
    session: DbSession, status: DisputeStatus | None = None
) -> list[DisputeOut]:
    return [_dispute(d, t) for d, t in await disputes.listing(session, status)]


@router.post("/disputes", status_code=201)
async def log_dispute(body: DisputeIn, admin: AuthUser, session: DbSession) -> DisputeOut:
    d = await disputes.log_by_hand(
        session, body.booking_id, body.amount_paise, body.reason, body.respond_by
    )
    await write_audit(session, admin.id, "dispute.log", "dispute", d.id, {"reason": body.reason})
    rows = await disputes.listing(session, None)
    return next(_dispute(x, t) for x, t in rows if x.id == d.id)


@router.post("/disputes/{dispute_id}/resolve")
async def resolve_dispute(
    dispute_id: uuid.UUID, body: DisputeResolveIn, admin: AuthUser, session: DbSession
) -> DisputeOut:
    d = await disputes.resolve(session, dispute_id, body.status, body.note)
    await write_audit(
        session, admin.id, f"dispute.{body.status.value}", "dispute", d.id, {"note": body.note}
    )
    rows = await disputes.listing(session, None)
    return next(_dispute(x, t) for x, t in rows if x.id == d.id)


# ---- the help desk ----


@router.get("/support")
async def inbox(session: DbSession, status: SupportStatus | None = None) -> list[SupportInboxRow]:
    return [
        SupportInboxRow(
            id=t.id, category=t.category, subject=t.subject, status=t.status, person=name,
            user_id=t.user_id, booking_id=t.booking_id, updated_at=t.updated_at,
        )
        for t, name in await support.inbox(session, status)
    ]  # fmt: skip


@router.get("/support/{ticket_id}")
async def read_conversation(ticket_id: uuid.UUID, session: DbSession) -> SupportInboxRow:
    t = await support._ticket(session, ticket_id)
    person = await session.get(Profile, t.user_id)
    return SupportInboxRow(
        id=t.id, category=t.category, subject=t.subject, status=t.status,
        person=person.full_name if person else "", user_id=t.user_id, booking_id=t.booking_id,
        updated_at=t.updated_at,
        messages=[
            SupportMessageOut(from_staff=m.from_staff, text=m.text, created_at=m.created_at)
            for m in await support.messages(session, t.id)
        ],
    )  # fmt: skip


@router.post("/support/{ticket_id}/reply")
async def answer(
    ticket_id: uuid.UUID, body: SupportReplyIn, admin: AuthUser, session: DbSession
) -> SupportTicketOut:
    t = await support._ticket(session, ticket_id)
    await support.add_message(session, t, admin.id, body.text, staff=True)
    await write_audit(session, admin.id, "support.reply", "support", t.id, {})
    return ticket_out(t, await support.messages(session, t.id))


@router.post("/support/{ticket_id}/close", status_code=204)
async def close(ticket_id: uuid.UUID, admin: AuthUser, session: DbSession) -> None:
    t = await support._ticket(session, ticket_id)
    t.status = SupportStatus.closed
    await write_audit(session, admin.id, "support.close", "support", t.id, {})


# ---- switches and numbers ----


@router.get("/flags")
async def list_flags(session: DbSession) -> list[FlagOut]:
    return [FlagOut(**f) for f in await flags.listing(session)]  # type: ignore[arg-type]


@router.put("/flags/{key}")
async def set_flag(key: str, body: FlagIn, admin: AuthUser, session: DbSession) -> FlagOut:
    row = await flags.set_flag(
        session, key, enabled=body.enabled, rollout_percent=body.rollout_percent, note=body.note
    )
    await write_audit(
        session, admin.id, "flag.set", "flag", row.id,
        {"key": key, "enabled": body.enabled, "percent": body.rollout_percent},
    )  # fmt: skip
    return next(FlagOut(**f) for f in await flags.listing(session) if f["key"] == key)  # type: ignore[arg-type]


@router.get("/funnel")
async def how_far_people_get(
    session: DbSession, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> FunnelOut:
    return await funnel.funnel(session, funnel.since_days(clock.utcnow(), days))
