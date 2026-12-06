"""The numbers behind the host's home screen: money, last parties, and what needs doing now."""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.announcement import Announcement
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus
from app.models.host_account import HostAccount
from app.models.party import Party
from app.models.payout import Payout
from app.schemas.host_home import Attention, HostBar, HostHome, HostTrust, NextPayout
from app.services.host_trust import (
    PARTIES_TO_TRUST,
    PAYOUT_DELAY_NEW,
    PAYOUT_DELAY_TRUSTED,
    qualifying_parties,
)
from app.services.payouts import party_money

SCAN_WINDOW = timedelta(hours=6)  # the door opens soon: open the scanner
ANNOUNCE_WINDOW = timedelta(days=3)  # a party this close with no update sent yet


async def host_home(session: AsyncSession, host_id: uuid.UUID) -> HostHome:
    now = clock.utcnow()
    parties = (
        await session.scalars(
            select(Party)
            .where(
                Party.host_id == host_id,
                Party.status.in_((PartyStatus.live, PartyStatus.completed)),
            )
            .order_by(Party.start_at, Party.id)
        )
    ).all()
    money = await party_money(session, [p.id for p in parties])
    payouts = {
        p.party_id: p
        for p in (await session.scalars(select(Payout).where(Payout.host_id == host_id))).all()
    }
    account = await session.get(HostAccount, host_id)
    qualifying = len((await qualifying_parties(session, [host_id])).get(host_id, set()))
    trusted = qualifying >= PARTIES_TO_TRUST

    def net(p: Party) -> int:
        return money[p.id].net_paise if p.id in money else 0

    def ended(p: Party) -> bool:
        return p.status == PartyStatus.completed or bool(p.end_at and p.end_at <= now)

    month = [
        p
        for p in parties
        if p.start_at and (p.start_at.year, p.start_at.month) == (now.year, now.month)
    ]
    paid = sum(x.amount_paise for x in payouts.values() if x.status.value == "paid")
    waiting = sum(x.amount_paise for x in payouts.values() if x.status.value != "paid")
    # A completed party with no payout row yet is still waiting: the release job has not run for it.
    delay = PAYOUT_DELAY_TRUSTED if trusted else PAYOUT_DELAY_NEW
    coming: list[NextPayout] = [
        NextPayout(
            amount_paise=x.amount_paise,
            on=x.release_after,
            party_title=p.title,
            status=x.status.value,
        )
        for p in parties
        if (x := payouts.get(p.id)) and x.status.value != "paid" and x.amount_paise > 0
    ]
    for p in parties:
        if p.id not in payouts and p.status == PartyStatus.completed and p.end_at and net(p) > 0:
            waiting += net(p)
            coming.append(
                NextPayout(
                    amount_paise=net(p), on=p.end_at + delay, party_title=p.title, status="expected"
                )
            )
    upcoming = sum(net(p) for p in parties if not ended(p) and p.id not in payouts)

    started = [p for p in parties if p.start_at and p.start_at <= now][-8:]
    recent = [
        HostBar(
            party_id=p.id,
            title=p.title,
            start_at=p.start_at,  # type: ignore[arg-type]
            seats_sold=money[p.id].seats if p.id in money else 0,
            capacity=p.capacity,
            net_paise=net(p),
        )
        for p in started
    ]

    attention: list[Attention] = []
    live = [p for p in parties if p.status == PartyStatus.live and not ended(p)]
    asked = dict(
        (
            await session.execute(
                select(Booking.party_id, func.count())
                .where(
                    Booking.party_id.in_([p.id for p in live]),
                    Booking.status == BookingStatus.requested,
                )
                .group_by(Booking.party_id)
            )
        ).all()
    )
    told = set(
        (
            await session.scalars(
                select(Announcement.party_id).where(Announcement.party_id.in_([p.id for p in live]))
            )
        ).all()
    )
    for p in live:
        if asked.get(p.id):
            attention.append(
                Attention(
                    kind="requests",
                    party_id=p.id,
                    title=p.title,
                    count=asked[p.id],
                    to=f"/host/p/{p.id}/guests",
                )
            )
        if p.start_at and p.start_at - SCAN_WINDOW <= now:
            attention.append(
                Attention(
                    kind="scan", party_id=p.id, title=p.title, count=1, to=f"/host/p/{p.id}/scan"
                )
            )
        elif p.start_at and now <= p.start_at <= now + ANNOUNCE_WINDOW and p.id not in told:
            attention.append(
                Attention(
                    kind="announce", party_id=p.id, title=p.title, count=1, to=f"/host/p/{p.id}"
                )
            )
    missing = not (account and account.payout_handle)
    if missing and (waiting or upcoming):
        attention.append(
            Attention(kind="payout_handle", party_id=None, title="", count=1, to="/verify")
        )

    return HostHome(
        month_paise=sum(net(p) for p in month),
        paid_paise=paid,
        waiting_paise=waiting,
        upcoming_paise=upcoming,
        next_payout=min(coming, key=lambda c: c.on) if coming else None,
        payout_handle_missing=missing,
        trust=HostTrust(trusted=trusted, qualifying=qualifying, needed=PARTIES_TO_TRUST),
        recent=recent,
        attention=attention,
    )
