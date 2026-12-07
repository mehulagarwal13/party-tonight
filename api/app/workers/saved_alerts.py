"""Tell people when a party they saved is about to sell out."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import transaction
from app.models.booking import ACTIVE_STATUSES, Booking
from app.models.enums import NotificationKind, PartyStatus
from app.models.party import Party, TicketTier
from app.models.saved import SavedParty
from app.services.notifications import not_sent, send_notification

SOON = timedelta(hours=48)
FEW = 5  # seats left that count as "filling up"


async def alert_saved_filling(session: AsyncSession, now: datetime) -> int:
    """One alert per person and party, only for a party starting within two days that has a few
    seats left and that the person has not already booked. Safe to run any number of times."""
    left = (
        select(
            TicketTier.party_id.label("pid"),
            func.sum(TicketTier.quantity - TicketTier.sold - TicketTier.held).label("left"),
        )
        .group_by(TicketTier.party_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(SavedParty.user_id, Party.id, Party.title, Party.slug, left.c.left)
            .join(Party, Party.id == SavedParty.party_id)
            .join(left, left.c.pid == Party.id)
            .where(
                Party.status == PartyStatus.live,
                Party.start_at > now,
                Party.start_at <= now + SOON,
                left.c.left > 0,
                left.c.left <= FEW,
                not_sent(NotificationKind.saved_filling, SavedParty.user_id, Party.id),
                ~select(Booking.id)
                .where(
                    Booking.party_id == Party.id,
                    Booking.guest_id == SavedParty.user_id,
                    Booking.status.in_(ACTIVE_STATUSES),
                )
                .exists(),
            )
        )
    ).all()
    sent = 0
    for user_id, party_id, title, slug, seats in rows:
        if await send_notification(
            session, user_id, NotificationKind.saved_filling,
            {"title": title, "left": int(seats), "party_slug": slug}, ref_id=party_id,
        ):  # fmt: skip
            sent += 1
    return sent


async def run() -> None:
    async with transaction() as session:
        await alert_saved_filling(session, clock.utcnow())


JOBS = [(900, run)]
