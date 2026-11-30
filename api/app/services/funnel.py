"""How far people get. Every step is counted from what already exists in the database, so there is
no tracking script to add, nothing to consent to, and the numbers cannot drift from the money."""

from datetime import datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, VerificationStatus
from app.models.party import Party
from app.models.party_views import PartyDayViews
from app.models.profile import Profile
from app.models.user import User
from app.schemas.ops import FunnelOut, FunnelStep

PAID = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)


async def funnel(session: AsyncSession, since: datetime) -> FunnelOut:
    """People who joined since `since`, and how many reached each step (ever)."""
    cohort = select(Profile.user_id).where(Profile.created_at >= since).subquery()
    n = lambda q: session.scalar(q)  # noqa: E731

    signed = await n(select(func.count()).select_from(cohort))
    verified = await n(
        select(func.count()).where(
            Profile.user_id.in_(select(cohort.c.user_id)),
            Profile.verification_status == VerificationStatus.verified,
        )
    )
    phone = await n(
        select(func.count()).where(
            User.id.in_(select(cohort.c.user_id)), User.phone_verified_at.is_not(None)
        )
    )
    tried = await n(
        select(func.count(distinct(Booking.guest_id))).where(
            Booking.guest_id.in_(select(cohort.c.user_id))
        )
    )
    paid = await n(
        select(func.count(distinct(Booking.guest_id))).where(
            Booking.guest_id.in_(select(cohort.c.user_id)), Booking.status.in_(PAID)
        )
    )
    came = await n(
        select(func.count(distinct(Booking.guest_id))).where(
            Booking.guest_id.in_(select(cohort.c.user_id)), Booking.checked_in_at.is_not(None)
        )
    )
    hosts = await n(
        select(func.count()).where(
            Profile.user_id.in_(select(cohort.c.user_id)), Profile.is_host.is_(True)
        )
    )
    listed = await n(
        select(func.count(distinct(Party.host_id))).where(
            Party.host_id.in_(select(cohort.c.user_id)), Party.status != PartyStatus.draft
        )
    )
    live = await n(
        select(func.count(distinct(Party.host_id))).where(
            Party.host_id.in_(select(cohort.c.user_id)),
            Party.status.in_((PartyStatus.live, PartyStatus.completed)),
        )
    )
    guests_steps = [
        ("Joined", signed), ("Identity verified", verified), ("Phone confirmed", phone),
        ("Started a booking", tried), ("Paid for a seat", paid), ("Came to a party", came),
    ]  # fmt: skip
    host_steps = [
        ("Started hosting", hosts),
        ("Sent a party for review", listed),
        ("Went live", live),
    ]

    views = await n(
        select(func.coalesce(func.sum(PartyDayViews.views), 0)).where(
            PartyDayViews.day >= since.date()
        )
    )
    started = await n(select(func.count()).where(Booking.created_at >= since))
    paid_bookings = await n(
        select(func.count()).where(Booking.created_at >= since, Booking.status.in_(PAID))
    )
    return FunnelOut(
        since=since,
        guests=[FunnelStep(step=s, people=int(v or 0)) for s, v in guests_steps],
        hosts=[FunnelStep(step=s, people=int(v or 0)) for s, v in host_steps],
        party_views=int(views or 0),
        bookings_started=int(started or 0),
        bookings_paid=int(paid_bookings or 0),
    )


def since_days(now: datetime, days: int) -> datetime:
    return now - timedelta(days=days)
