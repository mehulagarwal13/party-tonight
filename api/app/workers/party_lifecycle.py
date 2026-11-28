from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import transaction
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus
from app.models.party import Party


async def complete_finished_parties(session: AsyncSession, now: datetime) -> int:
    """Live parties past their end time become completed, and so do their attended or confirmed
    bookings (a completed booking with no check-in time is a no-show).

    Both statements are conditional updates, so running this twice, or from two workers at once,
    changes nothing the second time. Returns how many parties were completed.
    """
    done = (
        (
            await session.execute(
                update(Party)
                .where(Party.status == PartyStatus.live, Party.end_at < now)
                .values(status=PartyStatus.completed)
                .returning(Party.id)
            )
        )
        .scalars()
        .all()
    )
    if done:
        await session.execute(
            update(Booking)
            .where(
                Booking.party_id.in_(done),
                Booking.status.in_([BookingStatus.confirmed, BookingStatus.checked_in]),
            )
            .values(status=BookingStatus.completed)
        )
    return len(done)


async def cancel_unreviewed_pulled_parties(session: AsyncSession, now: datetime) -> int:
    """A party pulled from sale after reports that nobody approved before its start time is
    cancelled and every guest refunded: better a refund than guests at a door that will not open."""
    from app.services.host_cancel import cancel_all_bookings

    stale = (
        await session.scalars(
            select(Party).where(
                Party.status == PartyStatus.in_review,
                Party.published_at.is_not(None),  # it was live before it was pulled
                Party.start_at <= now,
            )
        )
    ).all()
    for party in stale:
        await cancel_all_bookings(session, party, "This listing could not be confirmed in time.")
    return len(stale)


async def run() -> None:
    async with transaction() as session:
        now = clock.utcnow()
        await complete_finished_parties(session, now)
        await cancel_unreviewed_pulled_parties(session, now)


JOBS = [(60, run)]
