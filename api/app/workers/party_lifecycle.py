import logging
import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import transaction
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, ProfileStatus
from app.models.party import Party
from app.models.profile import Profile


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


log = logging.getLogger("lifecycle")


async def _cancel_each(session_factory, ids: list[uuid.UUID], reason: str) -> int:  # type: ignore[no-untyped-def]
    """Cancel and refund each party in its OWN transaction: one stuck refund is logged and retried
    next minute, and never blocks other parties from completing or being paid."""
    from app.services.host_cancel import cancel_all_bookings

    done = 0
    for party_id in ids:
        try:
            async with session_factory() as session:
                party = await session.get(Party, party_id)
                if party is not None and party.status in (PartyStatus.in_review, PartyStatus.live):
                    await cancel_all_bookings(session, party, reason)
                    done += 1
        except Exception:  # noqa: BLE001
            log.exception("Could not cancel party %s; will retry", party_id)
    return done


async def cancel_unreviewed_pulled_parties(now: datetime) -> int:
    """A party pulled from sale after reports that nobody approved before its start time is
    cancelled and every guest refunded: better a refund than guests at a door that will not open."""
    async with transaction() as session:  # closed again before any party is touched
        ids = list(
            (
                await session.scalars(
                    select(Party.id).where(
                        Party.status == PartyStatus.in_review,
                        Party.published_at.is_not(None),  # it was live before it was pulled
                        Party.start_at <= now,
                    )
                )
            ).all()
        )
    return await _cancel_each(transaction, ids, "This listing could not be confirmed in time.")


async def cancel_parties_of_suspended_hosts(now: datetime) -> int:
    """Back-stop for a suspension whose clean-up failed: coming parties of suspended hosts are
    cancelled and refunded."""
    async with transaction() as session:
        ids = list(
            (
                await session.scalars(
                    select(Party.id)
                    .join(Profile, Profile.user_id == Party.host_id)
                    .where(
                        Profile.status == ProfileStatus.suspended,
                        Party.status.in_([PartyStatus.live, PartyStatus.in_review]),
                        Party.start_at > now,
                    )
                )
            ).all()
        )
    return await _cancel_each(transaction, ids, "The host's account was suspended.")


async def run() -> None:
    now = clock.utcnow()
    async with transaction() as session:
        await complete_finished_parties(session, now)
    # Each of these works in its own transactions: a failing refund must not undo the above.
    await cancel_unreviewed_pulled_parties(now)
    await cancel_parties_of_suspended_hosts(now)


JOBS = [(60, run)]
