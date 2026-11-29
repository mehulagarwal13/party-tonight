import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.schemas.messages import MessageIn, ThreadOut, ThreadRef, ThreadRow, UnreadOut
from app.services import messages

router = APIRouter(tags=["messages"])
_per_minute = RateLimiter(limit=20, window=60)  # a conversation, not a firehose
_new_threads = RateLimiter(limit=15, window=86_400)  # people a guest may start talking to per day


@router.get("/messages/threads")
async def inbox(user: AuthUser, session: DbSession) -> list[ThreadRow]:
    return await messages.inbox(session, user.id)


@router.get("/messages/unread")
async def unread(user: AuthUser, session: DbSession) -> UnreadOut:
    return UnreadOut(count=await messages.unread_total(session, user.id))


@router.get("/messages/by-party/{party_id}")
async def by_party(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> ThreadRef:
    """My thread with this party's host, if I have one."""
    return ThreadRef(id=await messages.thread_for_party(session, user.id, party_id))


@router.get("/messages/threads/{thread_id}")
async def open_thread(thread_id: uuid.UUID, user: AuthUser, session: DbSession) -> ThreadOut:
    return await messages.open_thread(session, user.id, thread_id)


@router.post("/messages/threads/{thread_id}", status_code=204)
async def reply(thread_id: uuid.UUID, body: MessageIn, user: AuthUser, session: DbSession) -> None:
    _per_minute.hit(str(user.id))
    await messages.send_in_thread(session, user.id, thread_id, body.body)


@router.post("/parties/{party_id}/messages", status_code=201)
async def ask_the_host(
    party_id: uuid.UUID, body: MessageIn, user: AuthUser, session: DbSession
) -> ThreadRef:
    """A guest writes to a party's host. The first message starts the thread."""
    _per_minute.hit(str(user.id))
    existing = await messages.thread_for_party(session, user.id, party_id)
    if existing is None:
        _new_threads.hit(str(user.id))
    return ThreadRef(id=await messages.send_as_guest(session, user.id, party_id, body.body))
