import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.enums import PartyStatus
from app.models.party import Party
from app.models.payout import Payout
from app.models.profile import Profile
from app.schemas.dashboard import Dashboard, DashboardParty, DashboardTotals, HostPayout
from app.services.payouts import party_money


async def dashboard(session: AsyncSession, host_id: uuid.UUID) -> Dashboard:
    parties = (
        await session.scalars(
            select(Party)
            .where(Party.host_id == host_id, Party.status != PartyStatus.draft)
            .order_by(Party.start_at.desc().nulls_last(), Party.id)
        )
    ).all()
    # Numbers come from the bookings themselves (never the tier counters), through the same
    # calculation the payout job uses, so the host sees exactly what they will be paid.
    money = await party_money(session, [p.id for p in parties])
    seats = {i: m.seats for i, m in money.items()}
    gross = {i: m.gross_paise for i, m in money.items()}
    net = {i: m.net_paise for i, m in money.items()}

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


_NOTE = {
    "held": "Waiting for our team: not enough guests were checked in.",
    "paused": "On hold while a report about this party is looked at.",
    "released": "Approved. It will be sent to your UPI id soon.",
    "paid": "Sent to your UPI id.",
}


async def payout_history(session: AsyncSession, host_id: uuid.UUID) -> list[HostPayout]:
    rows = (
        await session.execute(
            select(Payout, Party.title)
            .join(Party, Party.id == Payout.party_id)
            .where(Payout.host_id == host_id, Payout.amount_paise > 0)
            .order_by(Payout.release_after.desc(), Payout.id)
            .limit(100)
        )
    ).all()
    return [
        HostPayout(
            party_id=p.party_id,
            party_title=title,
            amount_paise=p.amount_paise,
            status=p.status.value,
            note=_NOTE[p.status.value],
            release_after=p.release_after,
            paid_at=p.paid_at,
            reference=p.payment_reference,
        )  # fmt: skip
        for p, title in rows
    ]
