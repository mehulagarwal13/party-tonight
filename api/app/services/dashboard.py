import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus
from app.models.party import Party
from app.models.profile import Profile
from app.schemas.dashboard import Dashboard, DashboardParty, DashboardTotals
from app.services.pricing import host_net

# Bookings whose money the host keeps. Cancelled, expired and rejected ones are not counted.
# (Part-refunded guest cancellations will add their kept share once the refund engine exists.)
KEPT = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)


async def dashboard(session: AsyncSession, host_id: uuid.UUID) -> Dashboard:
    parties = (
        await session.scalars(
            select(Party)
            .where(Party.host_id == host_id, Party.status != PartyStatus.draft)
            .order_by(Party.start_at.desc().nulls_last(), Party.id)
        )
    ).all()
    # Numbers come from the bookings themselves, never from the tier counters.
    rows = (
        await session.execute(
            select(Booking.party_id, Booking.quantity, Booking.amount_paise, Booking.commission_bps)
            .join(Party, Party.id == Booking.party_id)
            .where(Party.host_id == host_id, Booking.status.in_(KEPT))
        )
    ).all()
    seats: dict[uuid.UUID, int] = {}
    gross: dict[uuid.UUID, int] = {}
    net: dict[uuid.UUID, int] = {}
    for party_id, quantity, amount, bps in rows:
        seats[party_id] = seats.get(party_id, 0) + quantity
        gross[party_id] = gross.get(party_id, 0) + amount
        net[party_id] = net.get(party_id, 0) + host_net(
            amount, bps
        )  # rounded per booking, like quote()

    now = clock.utcnow()
    profile = await session.get(Profile, host_id)
    live = [p for p in parties if p.status == PartyStatus.live]
    return Dashboard(
        totals=DashboardTotals(
            live_parties=len(live),
            upcoming_parties=sum(1 for p in live if p.start_at and p.start_at > now),
            seats_sold=sum(seats.values()),
            gross_paise=sum(gross.values()),
            expected_payout_paise=sum(net.values()),
            strikes=profile.strikes if profile else 0,
        ),
        parties=[
            DashboardParty(
                id=p.id,
                title=p.title,
                status=p.status,
                start_at=p.start_at,
                capacity=p.capacity,
                seats_sold=seats.get(p.id, 0),
                gross_paise=gross.get(p.id, 0),
                expected_payout_paise=net.get(p.id, 0),
            )
            for p in parties
        ],
    )
