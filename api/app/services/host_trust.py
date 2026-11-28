"""Who counts as a trusted host. Trust is earned by parties that really happened, never by listing.

A party counts when it completed, at least MIN_GUESTS different people PAID and were checked in at
the door, and nobody reported it (an open or upheld report cancels the credit). A host needs
PARTIES_TO_TRUST of those. Until then they are a new host: every listing is reviewed, capacity is
capped, only one party can be in the pipeline, and payouts wait longer.

Only paying guests count, so free tickets handed to friends or puppet accounts earn nothing.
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
MIN_ATTENDED_SHARE = 0.5  # a payout needs at least this share of the sold seats to have come
ATTENDED = (BookingStatus.checked_in, BookingStatus.completed)
PAYOUT_DELAY_TRUSTED = timedelta(hours=24)
PAYOUT_DELAY_NEW = timedelta(hours=72)
PAYOUT_HANDLE_COOLDOWN = timedelta(days=7)  # after the payout account is changed


def _came(*, paid_only: bool = False):  # type: ignore[no-untyped-def]
    cond = [
        Booking.status.in_(ATTENDED),
        Booking.checked_in_at.is_not(None),
        Booking.guest_id != Party.host_id,  # the host never counts as their own guest
    ]
    if paid_only:
        cond.append(Booking.amount_paise > 0)
    return cond


def attended_guests(party_ids: list[uuid.UUID]):  # type: ignore[no-untyped-def]
    """Query: party id -> number of different guests who were checked in."""
    return (
        select(Booking.party_id, func.count(func.distinct(Booking.guest_id)).label("n"))
        .join(Party, Party.id == Booking.party_id)
        .where(Booking.party_id.in_(party_ids), *_came())
        .group_by(Booking.party_id)
    )


async def attendance(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not party_ids:
        return {}
    rows = await session.execute(attended_guests(party_ids))
    return {pid: int(n) for pid, n in rows.all()}


async def attended_seats(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Seats (not people) that were checked in: a booking for two counts as two."""
    if not party_ids:
        return {}
    rows = await session.execute(
        select(Booking.party_id, func.sum(Booking.quantity))
        .join(Party, Party.id == Booking.party_id)
        .where(Booking.party_id.in_(party_ids), *_came())
        .group_by(Booking.party_id)
    )
    return {pid: int(n) for pid, n in rows.all()}


async def qualifying_parties(
    session: AsyncSession, host_ids: list[uuid.UUID]
) -> dict[uuid.UUID, set[uuid.UUID]]:
    """host id -> the parties that earn trust credit."""
    if not host_ids:
        return {}
    guests = (
        select(func.count(func.distinct(Booking.guest_id)))
        .where(Booking.party_id == Party.id, *_came(paid_only=True))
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
        select(Party.host_id, Party.id).where(
            Party.host_id.in_(host_ids),
            Party.status == PartyStatus.completed,
            guests >= MIN_GUESTS,
            ~flagged,
        )
    )
    out: dict[uuid.UUID, set[uuid.UUID]] = {}
    for host, party in rows.all():
        out.setdefault(host, set()).add(party)
    return out


async def trusted_hosts(
    session: AsyncSession, host_ids: list[uuid.UUID], *, ignoring: uuid.UUID | None = None
) -> set[uuid.UUID]:
    """Hosts with enough qualifying parties. `ignoring` leaves one party out of the count, so a
    party being paid out cannot vouch for itself."""
    found = await qualifying_parties(session, host_ids)
    return {h for h, ps in found.items() if len(ps - {ignoring}) >= PARTIES_TO_TRUST}


async def is_new_host(session: AsyncSession, host_id: uuid.UUID) -> bool:
    return host_id not in await trusted_hosts(session, [host_id])
