"""One note from the host to everyone holding a ticket. Each person is alerted once."""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.announcement import Announcement
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus
from app.models.party import Party
from app.schemas.host_extras import AnnouncementOut
from app.services import flags
from app.services.blocks import hidden_hosts
from app.services.notifications import send_notification

PER_DAY = 3
# Paid guests only: updates often carry the gate code or flat number, which an unpaid 10-minute
# hold must not see (the same rule as the address, services/access.py).
HOLDERS = (BookingStatus.confirmed, BookingStatus.checked_in)


async def post(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, text: str
) -> AnnouncementOut:
    await flags.require(session, "announcements", host_id)
    party = await session.get(Party, party_id)
    if party is None or party.host_id != host_id:
        raise ApiError(404, "not_found", "Party not found.")
    now = clock.utcnow()
    if party.status != PartyStatus.live or party.end_at is None or party.end_at <= now:
        raise ApiError(409, "not_live", "You can send updates while the party is live.")
    recent = await session.scalar(
        select(func.count()).where(
            Announcement.party_id == party_id, Announcement.created_at > now - timedelta(days=1)
        )
    )
    if int(recent or 0) >= PER_DAY:
        raise ApiError(429, "too_many_updates", f"At most {PER_DAY} updates a day.")
    row = Announcement(party_id=party_id, author_id=host_id, text=text.strip())
    session.add(row)
    await session.flush()
    guests = (
        await session.scalars(
            select(Booking.guest_id)
            .where(
                Booking.party_id == party_id,
                Booking.status.in_(HOLDERS),
                Booking.guest_id.not_in(hidden_hosts(host_id)),  # nobody who blocked the host
            )
            .distinct()
        )
    ).all()
    for guest_id in guests:
        await send_notification(
            session,
            guest_id,
            NotificationKind.new_announcement,
            {"title": party.title, "text": row.text[:300], "party_id": str(party_id)},
            ref_id=row.id,
        )
    return AnnouncementOut(id=row.id, text=row.text, created_at=row.created_at)


async def for_party(
    session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID
) -> list[AnnouncementOut]:
    """The host and people with a ticket can read the updates."""
    party = await session.get(Party, party_id)
    if party is None:
        raise ApiError(404, "not_found", "Party not found.")
    if party.host_id != user_id and not await session.scalar(
        select(Booking.id).where(
            Booking.party_id == party_id, Booking.guest_id == user_id, Booking.status.in_(HOLDERS)
        )
    ):
        raise ApiError(404, "not_found", "Party not found.")
    rows = await session.scalars(
        select(Announcement)
        .where(Announcement.party_id == party_id)
        .order_by(Announcement.created_at.desc())
        .limit(20)
    )
    return [AnnouncementOut(id=r.id, text=r.text, created_at=r.created_at) for r in rows]
