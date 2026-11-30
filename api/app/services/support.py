"""A help desk in the app: people write to us about a booking, a payment or their safety, and an
admin answers. Replies alert the person; the conversation stays on one ticket."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import NotificationKind, SupportCategory, SupportStatus
from app.models.profile import Profile
from app.models.support import SupportMessage, SupportTicket
from app.services.notifications import send_notification

MAX_OPEN = 5  # open tickets one person may have at once


async def open_ticket(
    session: AsyncSession,
    user_id: uuid.UUID,
    category: SupportCategory,
    subject: str,
    text: str,
    booking_id: uuid.UUID | None,
) -> SupportTicket:
    open_now = await session.scalar(
        select(func.count()).where(
            SupportTicket.user_id == user_id, SupportTicket.status != SupportStatus.closed
        )
    )
    if int(open_now or 0) >= MAX_OPEN:
        raise ApiError(409, "too_many_open", "Please wait for a reply to your open messages first.")
    if booking_id is not None:
        owner = await session.scalar(select(Booking.guest_id).where(Booking.id == booking_id))
        if owner != user_id:  # only my own booking can be attached
            raise ApiError(404, "not_found", "Booking not found.")
    ticket = SupportTicket(
        user_id=user_id, category=category, subject=subject.strip(), booking_id=booking_id
    )
    session.add(ticket)
    await session.flush()
    session.add(
        SupportMessage(ticket_id=ticket.id, author_id=user_id, from_staff=False, text=text.strip())
    )
    await session.flush()
    return ticket


async def _ticket(session: AsyncSession, ticket_id: uuid.UUID) -> SupportTicket:
    ticket = await session.get(SupportTicket, ticket_id)
    if ticket is None:
        raise ApiError(404, "not_found", "Message not found.")
    return ticket


async def my_ticket(
    session: AsyncSession, user_id: uuid.UUID, ticket_id: uuid.UUID
) -> SupportTicket:
    ticket = await _ticket(session, ticket_id)
    if ticket.user_id != user_id:
        raise ApiError(404, "not_found", "Message not found.")
    return ticket


async def add_message(
    session: AsyncSession, ticket: SupportTicket, author_id: uuid.UUID, text: str, *, staff: bool
) -> None:
    if ticket.status == SupportStatus.closed and not staff:
        raise ApiError(409, "closed", "This conversation is closed. Start a new message.")
    session.add(
        SupportMessage(
            ticket_id=ticket.id, author_id=author_id, from_staff=staff, text=text.strip()
        )
    )
    ticket.status = SupportStatus.answered if staff else SupportStatus.open
    await session.flush()
    if staff:
        await send_notification(
            session,
            ticket.user_id,
            NotificationKind.support_reply,
            {"subject": ticket.subject[:80]},
        )


async def messages(session: AsyncSession, ticket_id: uuid.UUID) -> list[SupportMessage]:
    return list(
        await session.scalars(
            select(SupportMessage)
            .where(SupportMessage.ticket_id == ticket_id)
            .order_by(SupportMessage.created_at, SupportMessage.id)
        )
    )


async def mine(session: AsyncSession, user_id: uuid.UUID) -> list[SupportTicket]:
    return list(
        await session.scalars(
            select(SupportTicket)
            .where(SupportTicket.user_id == user_id)
            .order_by(SupportTicket.updated_at.desc())
            .limit(50)
        )
    )


async def inbox(
    session: AsyncSession, status: SupportStatus | None
) -> list[tuple[SupportTicket, str]]:
    q = (
        select(SupportTicket, Profile.full_name)
        .join(Profile, Profile.user_id == SupportTicket.user_id)
        .order_by(SupportTicket.updated_at.desc())
        .limit(100)
    )
    if status:
        q = q.where(SupportTicket.status == status)
    return [(t, name) for t, name in (await session.execute(q)).all()]
