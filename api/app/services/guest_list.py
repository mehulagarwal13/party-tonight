import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.party import Party, TicketTier
from app.models.profile import Profile
from app.schemas.guests import GuestCounts, GuestList, GuestRow
from app.services import cohosts
from app.services.profiles import age_range, photo_url
from app.services.reputation import guest_stats
from app.services.verification import age_years

SHOWN = (
    BookingStatus.requested,
    BookingStatus.pending_payment,
    BookingStatus.confirmed,
    BookingStatus.checked_in,
)


async def owned_party(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> Party:
    party = await session.get(Party, party_id)
    if party is None or party.host_id != host_id:  # someone else's party looks like a missing one
        raise ApiError(404, "not_found", "Party not found.")
    return party


async def door_party(session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID) -> Party:
    """For reading the guest list: the host or an accepted co-host."""
    return await cohosts.staff_party(session, user_id, party_id)


async def list_guests(
    session: AsyncSession,
    host_id: uuid.UUID,
    party_id: uuid.UUID,
    *,
    status: BookingStatus | None = None,
    q: str | None = None,
) -> GuestList:
    await door_party(session, host_id, party_id)  # host_id is whoever is asking
    base = (
        select(Booking, Profile, TicketTier.name)
        .join(Profile, Profile.user_id == Booking.guest_id)
        .join(TicketTier, TicketTier.id == Booking.tier_id)
        .where(Booking.party_id == party_id, Booking.status.in_(SHOWN))
    )
    totals = await session.execute(
        select(Booking.status, func.count())
        .where(Booking.party_id == party_id, Booking.status.in_(SHOWN))
        .group_by(Booking.status)
    )
    by_status = {s: n for s, n in totals.all()}
    if status:
        base = base.where(Booking.status == status)
    if q and q.strip():
        # Prefix of the full name = first name. Matching anywhere would let a host probe surnames.
        first = (
            q.split()[0] if q.split() else ""
        )  # one word: a space would let a host probe surnames
        base = base.where(Profile.full_name.istartswith(first, autoescape=True))
    rows = (await session.execute(base.order_by(Booking.created_at, Booking.id).limit(500))).all()
    today = clock.utcnow().date()
    stats = await guest_stats(session, [b.guest_id for b, _, _ in rows])
    return GuestList(
        counts=GuestCounts(**{s.value: by_status.get(s, 0) for s in SHOWN}),
        guests=[
            GuestRow(
                booking_id=b.id,
                first_name=p.full_name.split()[0],
                photo_url=photo_url(p),
                age_range=age_range(age_years(p.dob, today)),
                quantity=b.quantity,
                companions=b.companions or [],
                status=b.status,
                tier_name=tier_name,
                request_note=b.request_note,
                checked_in_at=b.checked_in_at,
                stats=stats.get(b.guest_id),
            )
            for b, p, tier_name in rows
        ],
    )


async def request_for_host(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> Booking:
    """A pending join request on this host's party; anything else is a 404 or a 409."""
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise ApiError(404, "not_found", "Request not found.")
    await owned_party(session, host_id, booking.party_id)
    if booking.status != BookingStatus.requested:
        raise ApiError(409, "not_a_request", "This booking is not waiting for a decision.")
    return booking
