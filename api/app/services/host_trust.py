"""Who counts as a trusted host. Trust is earned by parties that really happened, never by listing.

A party counts when it completed, at least MIN_GUESTS different people were checked in at the
door, and nobody reported it (an open or upheld report cancels the credit). A host needs
PARTIES_TO_TRUST of those. Until then they are a new host: every listing is reviewed, capacity is
capped, only one party can be in the pipeline, and payouts wait longer.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, ReportStatus
from app.models.party import Party
from app.models.review import Report

MIN_GUESTS = 3
PARTIES_TO_TRUST = 2
ATTENDED = (BookingStatus.checked_in, BookingStatus.completed)
PAYOUT_DELAY_TRUSTED = timedelta(hours=24)
PAYOUT_DELAY_NEW = timedelta(hours=72)
PAYOUT_HANDLE_COOLDOWN = timedelta(days=7)  # after the payout account is changed


def attended_guests(party_ids: list[uuid.UUID]):  # type: ignore[no-untyped-def]
    """Query: party id -> number of different guests who were checked in (the host never counts)."""
    return (
        select(Booking.party_id, func.count(func.distinct(Booking.guest_id)).label("n"))
        .join(Party, Party.id == Booking.party_id)
        .where(
            Booking.party_id.in_(party_ids),
            Booking.status.in_(ATTENDED),
            Booking.checked_in_at.is_not(None),
            Booking.guest_id != Party.host_id,
        )
        .group_by(Booking.party_id)
    )


async def attendance(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not party_ids:
        return {}
    rows = await session.execute(attended_guests(party_ids))
    return {pid: int(n) for pid, n in rows.all()}


async def trusted_hosts(session: AsyncSession, host_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not host_ids:
        return set()
    guests = (
        select(func.count(func.distinct(Booking.guest_id)))
        .where(
            Booking.party_id == Party.id,
            Booking.status.in_(ATTENDED),
            Booking.checked_in_at.is_not(None),
            Booking.guest_id != Party.host_id,
        )
        .scalar_subquery()
    )
    flagged = (
        select(Report.id)
        .where(
            Report.party_id == Party.id,
            Report.status.in_([ReportStatus.open, ReportStatus.resolved]),
        )
        .exists()
    )
    rows = await session.execute(
        select(Party.host_id, func.count())
        .where(
            Party.host_id.in_(host_ids),
            Party.status == PartyStatus.completed,
            guests >= MIN_GUESTS,
            ~flagged,
        )
        .group_by(Party.host_id)
    )
    return {host for host, n in rows.all() if n >= PARTIES_TO_TRUST}


async def is_new_host(session: AsyncSession, host_id: uuid.UUID) -> bool:
    return host_id not in await trusted_hosts(session, [host_id])
