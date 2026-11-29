import uuid
from datetime import date, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.booking import Booking, Waitlist
from app.models.enums import BookingStatus, PartyStatus, WaitlistStatus
from app.models.message import Conversation
from app.models.party import Party, PartyPhoto
from app.models.party_views import PartyDayViews
from app.models.saved import SavedParty
from app.schemas.insights import PartyInsights, ViewDay
from app.services.guest_list import owned_party

STANDS = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)


async def count_view(session: AsyncSession, slug: str) -> None:
    """Add one to today's count for a live party. One atomic UPDATE; the first view of the day
    inserts the row, and two first views at once cannot both insert."""
    party_id = await session.scalar(
        select(Party.id).where(Party.slug == slug, Party.status == PartyStatus.live)
    )
    if party_id is None:
        return  # nothing to count (and no reason to tell a crawler)
    today = clock.utcnow().date()
    bump = (
        update(PartyDayViews)
        .where(PartyDayViews.party_id == party_id, PartyDayViews.day == today)
        .values(views=PartyDayViews.views + 1)
    )
    if (await session.execute(bump)).rowcount:  # type: ignore[attr-defined]
        return
    try:
        async with session.begin_nested():
            session.add(PartyDayViews(party_id=party_id, day=today, views=1))
    except IntegrityError:  # someone else inserted today's row a moment ago
        await session.execute(bump)


async def insights(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> PartyInsights:
    party = await owned_party(session, host_id, party_id)
    today = clock.utcnow().date()
    rows = (
        await session.execute(
            select(PartyDayViews.day, PartyDayViews.views).where(PartyDayViews.party_id == party_id)
        )
    ).all()
    by_day: dict[date, int] = {d: v for d, v in rows}
    total = sum(by_day.values())
    week = [
        ViewDay(day=today - timedelta(days=i), views=by_day.get(today - timedelta(days=i), 0))
        for i in range(6, -1, -1)
    ]
    saves = int(
        await session.scalar(select(func.count()).where(SavedParty.party_id == party_id)) or 0
    )
    questions = int(
        await session.scalar(
            select(func.count()).where(
                Conversation.party_id == party_id, Conversation.message_count > 0
            )
        )
        or 0
    )
    bookings, seats = (
        await session.execute(
            select(func.count(), func.coalesce(func.sum(Booking.quantity), 0)).where(
                Booking.party_id == party_id, Booking.status.in_(STANDS)
            )
        )
    ).one()
    waitlist = int(
        await session.scalar(
            select(func.count()).where(
                Waitlist.party_id == party_id, Waitlist.status == WaitlistStatus.waiting
            )
        )
        or 0
    )
    photos = int(
        await session.scalar(select(func.count()).where(PartyPhoto.party_id == party_id)) or 0
    )
    conversion = round(int(bookings) * 100 / total, 1) if total else 0.0
    tips: list[str] = []
    if party.status == PartyStatus.live:
        if total >= 20 and int(bookings) == 0:
            tips.append(
                "People are looking but nobody has booked yet. Re-read your description and "
                "check the price against similar parties."
            )
        if photos < 3:
            tips.append("Add more photos so people can picture the night.")
        if questions > 0 and int(bookings) == 0:
            tips.append(
                "Guests are asking questions. A quick reply is the best way to win a booking."
            )
        if saves >= 3 and int(bookings) < saves:
            tips.append(
                f"{saves} people saved this party. They are told when seats are nearly gone."
            )
    return PartyInsights(
        views=total, views_last_7_days=week, saves=saves, questions=questions,
        bookings=int(bookings), seats_sold=int(seats), waitlist=waitlist,
        conversion_percent=conversion, tips=tips,
    )  # fmt: skip
