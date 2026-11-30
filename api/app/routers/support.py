import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser, OptionalUser
from app.schemas.ops import (
    SupportIn,
    SupportMessageOut,
    SupportReplyIn,
    SupportTicketOut,
)
from app.services import flags, support

router = APIRouter(tags=["support"])
_new = RateLimiter(limit=10, window=3600)
_reply = RateLimiter(limit=30, window=3600)


def _out(ticket, msgs=None) -> SupportTicketOut:  # type: ignore[no-untyped-def]
    return SupportTicketOut(
        id=ticket.id, category=ticket.category, subject=ticket.subject, status=ticket.status,
        booking_id=ticket.booking_id, updated_at=ticket.updated_at,
        messages=[
            SupportMessageOut(from_staff=m.from_staff, text=m.text, created_at=m.created_at)
            for m in (msgs or [])
        ],
    )  # fmt: skip


@router.post("/support", status_code=201)
async def write_to_us(body: SupportIn, user: AuthUser, session: DbSession) -> SupportTicketOut:
    _new.hit(str(user.id))
    t = await support.open_ticket(
        session, user.id, body.category, body.subject, body.text, body.booking_id
    )
    return _out(t, await support.messages(session, t.id))


@router.get("/me/support")
async def my_messages(user: AuthUser, session: DbSession) -> list[SupportTicketOut]:
    return [_out(t) for t in await support.mine(session, user.id)]


@router.get("/me/support/{ticket_id}")
async def one_conversation(
    ticket_id: uuid.UUID, user: AuthUser, session: DbSession
) -> SupportTicketOut:
    t = await support.my_ticket(session, user.id, ticket_id)
    return _out(t, await support.messages(session, t.id))


@router.post("/me/support/{ticket_id}/reply")
async def write_again(
    ticket_id: uuid.UUID, body: SupportReplyIn, user: AuthUser, session: DbSession
) -> SupportTicketOut:
    _reply.hit(str(user.id))
    t = await support.my_ticket(session, user.id, ticket_id)
    await support.add_message(session, t, user.id, body.text, staff=False)
    return _out(t, await support.messages(session, t.id))


@router.get("/flags")
async def my_flags(session: DbSession, viewer: OptionalUser) -> dict[str, bool]:
    """Which optional features are on for me. The app hides what is off."""
    return await flags.evaluate(session, viewer.id if viewer else None)
