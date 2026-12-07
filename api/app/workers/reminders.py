import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import transaction
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus
from app.models.party import Party
from app.services.notifications import not_sent, send_notification

REMIND_BEFORE = timedelta(hours=24)
ASK_AFTER = timedelta(hours=2)
ASK_FOR = timedelta(days=14)  # matches the review window


async def send_reminders(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Reminders a day ahead to confirmed guests; rating requests two hours after the end to the
    host and every guest who checked in. Each person gets each message once (ref_id dedupes), so the
    job can run as often as it likes."""
    reminded = asked = 0
    upcoming = (
        await session.execute(
            select(Party, Booking.guest_id)
            .join(Booking, Booking.party_id == Party.id)
            .where(
                Party.status == PartyStatus.live,
                Party.start_at > now,
                Party.start_at <= now + REMIND_BEFORE,
                Booking.status == BookingStatus.confirmed,
                not_sent(NotificationKind.party_reminder, Booking.guest_id, Party.id),
            )
        )
    ).all()
    for party, guest_id in upcoming:
        if await send_notification(
            session,
            guest_id,
            NotificationKind.party_reminder,
            {"title": party.title, "party_id": str(party.id)},
            ref_id=party.id,
        ):
            reminded += 1

    over = (
        await session.scalars(
            select(Party).where(
                Party.status.in_([PartyStatus.live, PartyStatus.completed]),
                Party.end_at <= now - ASK_AFTER,
                Party.end_at >= now - ASK_FOR,
            )
        )
    ).all()
    for party in over:
        guests = (
            await session.scalars(
                select(Booking.guest_id).where(
                    Booking.party_id == party.id,
                    Booking.status.in_([BookingStatus.checked_in, BookingStatus.completed]),
                    Booking.checked_in_at.is_not(None),
                    not_sent(NotificationKind.rating_request, Booking.guest_id, party.id),
                )
            )
        ).all()
        # nobody came (or everyone was asked already): nothing to send
        people: list[uuid.UUID] = [party.host_id, *guests] if guests else []
        for person in people:
            if await send_notification(
                session,
                person,
                NotificationKind.rating_request,
                {"title": party.title},
                ref_id=party.id,
            ):
                asked += 1
    return {"reminders": reminded, "rating_requests": asked}


async def run() -> None:
    async with transaction() as session:
        await send_reminders(session, clock.utcnow())


JOBS = [(600, run)]
