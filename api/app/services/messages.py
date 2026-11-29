"""Messages between a guest and a host. They exist so questions stay on the platform, where we can
protect people, so contact details are held back until a booking is confirmed."""

import re
import uuid

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, ProfileStatus
from app.models.message import Conversation, Message
from app.models.party import Party
from app.models.profile import Profile
from app.models.user import User
from app.schemas.messages import MessageOut, ThreadOut, ThreadRow
from app.services.blocks import require_clear
from app.services.notifications import send_notification
from app.services.profiles import photo_url

MAX_MESSAGES = 500  # per thread
TALKABLE = (PartyStatus.live, PartyStatus.completed)
CONFIRMED = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)

# A phone number, an email, a link, or an invitation to talk elsewhere.
_CONTACT = re.compile(
    r"(\+?\d[\d\s().-]{7,}\d)"  # 9+ digits, however they are spaced
    r"|([\w.+-]+@[\w-]+\.[\w.]+)"
    r"|(https?://|www\.)"
    r"|(\b[\w-]+\.(com|in|co|me|app|link|ly|io)\b)"
    r"|(whats\s?app|telegram|signal\b)",
    re.I,
)


def has_contact_details(text: str) -> bool:
    return bool(_CONTACT.search(text))


async def _can_share_contact(
    session: AsyncSession, party_id: uuid.UUID, guest_id: uuid.UUID
) -> bool:
    return (
        await session.scalar(
            select(Booking.id)
            .where(
                Booking.party_id == party_id,
                Booking.guest_id == guest_id,
                Booking.status.in_(CONFIRMED),
            )
            .limit(1)
        )
    ) is not None


async def _mine(
    session: AsyncSession, conversation_id: uuid.UUID, user_id: uuid.UUID
) -> Conversation:
    c = await session.get(Conversation, conversation_id)
    if c is None or user_id not in (c.guest_id, c.host_id):  # someone else's thread looks missing
        raise ApiError(404, "not_found", "Conversation not found.")
    return c


def _require_phone(user: User) -> None:
    if get_settings().enforce_trust_gates and user.phone_verified_at is None:
        raise ApiError(
            403,
            "not_verified",
            "Confirm your phone number to send messages.",
            {"phone": "Confirm your phone number"},
        )


async def _append(
    session: AsyncSession, convo: Conversation, sender_id: uuid.UUID, body: str, party: Party
) -> None:
    body = body.strip()
    if not body:
        raise ApiError(422, "validation_error", "Write a message first.", {"body": "Required"})
    if convo.message_count >= MAX_MESSAGES:
        raise ApiError(
            409, "thread_full", "This conversation is full. Contact support if you still need help."
        )
    await require_clear(session, convo.guest_id, convo.host_id)  # nobody can write across a block
    guest_sends = sender_id == convo.guest_id
    if not await _can_share_contact(
        session, convo.party_id, convo.guest_id
    ) and has_contact_details(body):
        raise ApiError(
            422, "contact_info_blocked",
            "Phone numbers, emails and links can be shared once the booking is confirmed. "
            "Keeping chat here keeps everyone safe.",
            {"body": "Remove contact details for now"},
        )  # fmt: skip
    now = clock.utcnow()
    # One atomic step hands out the next number, so two messages sent at the same instant can
    # never share a place in the thread (and the order never depends on timestamps).
    seq = (
        await session.execute(
            update(Conversation)
            .where(Conversation.id == convo.id)
            .values(message_count=Conversation.message_count + 1)
            .returning(Conversation.message_count)
        )
    ).scalar_one()
    convo.message_count = seq
    session.add(Message(conversation_id=convo.id, sender_id=sender_id, body=body, seq=seq))
    convo.last_message_at, convo.last_message_preview = now, body[:100]
    recipient = convo.host_id if guest_sends else convo.guest_id
    was_unread = convo.host_unread if guest_sends else convo.guest_unread
    if guest_sends:
        convo.host_unread += 1
    else:
        convo.guest_unread += 1
    await session.flush()
    if was_unread == 0:  # one nudge per burst: not one alert per message
        sender = await session.get(Profile, sender_id)
        await send_notification(
            session, recipient, NotificationKind.new_message,
            {
                "name": sender.full_name.split()[0] if sender else "Someone",
                "title": party.title,
                "conversation_id": str(convo.id),
            },
        )  # fmt: skip


async def send_as_guest(
    session: AsyncSession, guest_id: uuid.UUID, party_id: uuid.UUID, body: str
) -> uuid.UUID:
    """A guest writes to a party's host, starting the thread if it is the first message."""
    guest = await session.get(User, guest_id)
    party = await session.get(Party, party_id)
    if guest is None or party is None or party.status not in TALKABLE:
        raise ApiError(404, "not_found", "Party not found.")
    if party.host_id == guest_id:
        raise ApiError(403, "own_party", "You cannot message yourself.")
    _require_phone(guest)
    await require_clear(session, guest_id, party.host_id)
    convo = await session.scalar(
        select(Conversation).where(
            Conversation.party_id == party_id, Conversation.guest_id == guest_id
        )
    )
    if convo is None:
        host = await session.get(Profile, party.host_id)
        if host is None or host.status != ProfileStatus.active:
            raise ApiError(404, "not_found", "Party not found.")
        convo = Conversation(party_id=party_id, guest_id=guest_id, host_id=party.host_id)
        try:
            async with session.begin_nested():  # a double tap creates one thread, not two
                session.add(convo)
        except IntegrityError:
            convo = await session.scalar(
                select(Conversation).where(
                    Conversation.party_id == party_id, Conversation.guest_id == guest_id
                )
            )
            assert convo is not None
    await _append(session, convo, guest_id, body, party)
    return convo.id


async def send_in_thread(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID, body: str
) -> None:
    convo = await _mine(session, conversation_id, user_id)
    user = await session.get(User, user_id)
    assert user is not None
    _require_phone(user)
    party = await session.get(Party, convo.party_id)
    assert party is not None
    await _append(session, convo, user_id, body, party)


async def open_thread(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> ThreadOut:
    """The messages, oldest first. Opening a thread marks it read for the person opening it."""
    convo = await _mine(session, conversation_id, user_id)
    i_am_host = user_id == convo.host_id
    if i_am_host:
        convo.host_unread = 0
    else:
        convo.guest_unread = 0
    party = await session.get(Party, convo.party_id)
    other = await session.get(Profile, convo.guest_id if i_am_host else convo.host_id)
    assert party is not None and other is not None
    rows = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == convo.id)
            .order_by(Message.seq)
            .limit(MAX_MESSAGES)
        )
    ).all()
    return ThreadOut(
        id=convo.id,
        party_id=party.id,
        party_title=party.title,
        party_slug=party.slug,
        other_first_name=other.full_name.split()[0]
        if other.status == ProfileStatus.active
        else "Former member",
        other_photo_url=photo_url(other) if other.status == ProfileStatus.active else None,
        i_am_host=i_am_host,
        can_share_contact=await _can_share_contact(session, convo.party_id, convo.guest_id),
        messages=[
            MessageOut(id=m.id, mine=m.sender_id == user_id, body=m.body, created_at=m.created_at)
            for m in rows
        ],
    )


async def inbox(session: AsyncSession, user_id: uuid.UUID) -> list[ThreadRow]:
    rows = (
        await session.execute(
            select(Conversation, Party.title)
            .join(Party, Party.id == Conversation.party_id)
            .where(
                or_(Conversation.guest_id == user_id, Conversation.host_id == user_id),
                Conversation.message_count > 0,
            )
            .order_by(Conversation.last_message_at.desc(), Conversation.id)
            .limit(100)
        )
    ).all()
    others = {
        p.user_id: p
        for p in (
            await session.scalars(
                select(Profile).where(
                    Profile.user_id.in_(
                        {c.guest_id if c.host_id == user_id else c.host_id for c, _ in rows}
                    )
                )
            )
        ).all()
    }
    out: list[ThreadRow] = []
    for c, title in rows:
        host_side = c.host_id == user_id
        o = others.get(c.guest_id if host_side else c.host_id)
        active = o is not None and o.status == ProfileStatus.active
        out.append(
            ThreadRow(
                id=c.id,
                party_title=title,
                other_first_name=o.full_name.split()[0] if o and active else "Former member",
                other_photo_url=photo_url(o) if o and active else None,
                i_am_host=host_side,
                last_message=c.last_message_preview,
                last_message_at=c.last_message_at,
                unread=c.host_unread if host_side else c.guest_unread,
            )  # fmt: skip
        )
    return out


async def unread_total(session: AsyncSession, user_id: uuid.UUID) -> int:
    as_guest = await session.scalar(
        select(func.sum(Conversation.guest_unread)).where(Conversation.guest_id == user_id)
    )
    as_host = await session.scalar(
        select(func.sum(Conversation.host_unread)).where(Conversation.host_id == user_id)
    )
    return int(as_guest or 0) + int(as_host or 0)


async def thread_for_party(
    session: AsyncSession, guest_id: uuid.UUID, party_id: uuid.UUID
) -> uuid.UUID | None:
    return await session.scalar(
        select(Conversation.id).where(
            Conversation.party_id == party_id,
            Conversation.guest_id == guest_id,
            Conversation.message_count > 0,
        )
    )
