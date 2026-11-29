import asyncio
from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.booking import Waitlist
from app.models.enums import BookingStatus, PartyStatus
from app.models.party import TicketTier
from app.models.party_views import PartyDayViews
from app.models.saved import SavedParty

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
BASE = "/api/v1"


async def view(client, party):
    return await client.post(f"{BASE}/parties/{party.slug}/view")


async def test_views_are_counted_per_day_and_shown_to_the_host(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=5))
    for _ in range(3):
        assert (await view(client, party)).status_code == 204
    freeze_time(NOW + timedelta(days=1))
    await view(client, party)
    out = (await client.get(f"{BASE}/host/parties/{party.id}/insights", headers=auth(host))).json()
    assert out["views"] == 4
    days = {d["day"]: d["views"] for d in out["views_last_7_days"]}
    assert (
        days[NOW.date().isoformat()] == 3
        and days[(NOW + timedelta(days=1)).date().isoformat()] == 1
    )
    assert len(out["views_last_7_days"]) == 7


async def test_simultaneous_first_views_all_count(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=NOW + timedelta(days=5))
    from app.core import ratelimit

    ratelimit.reset_all()
    await asyncio.gather(*[view(client, party) for _ in range(12)])
    async with SessionLocal() as s:
        rows = (await s.scalars(select(PartyDayViews))).all()
        assert len(rows) == 1 and rows[0].views == 12  # one row for the day, nothing lost


async def test_only_live_parties_are_counted_and_the_counter_cannot_be_inflated(
    client, freeze_time
):
    freeze_time(NOW)
    host = await make_user()
    draft = await make_party(host, status=PartyStatus.draft, slug="my-draft-party")
    assert (await view(client, draft)).status_code == 204
    assert (
        await client.post(f"{BASE}/parties/no-such-party/view")
    ).status_code == 204  # says nothing
    async with SessionLocal() as s:
        assert (await s.scalars(select(PartyDayViews))).all() == []
    live = await make_party(host, start_at=NOW + timedelta(days=5))
    codes = [(await view(client, live)).status_code for _ in range(22)]
    assert codes[:20] == [204] * 20 and codes[20:] == [429, 429]


async def test_the_insights_bring_together_saves_questions_bookings_and_the_waitlist(
    client, freeze_time
):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(days=5), tiers=[("Regular", 50000, 10, 2)], photos=1
    )
    guests = [await make_user() for _ in range(4)]
    async with SessionLocal() as s:
        for g in guests[:3]:
            s.add(SavedParty(user_id=g.id, party_id=party.id))
        tier = (await s.scalars(select(TicketTier))).one()
        s.add(Waitlist(party_id=party.id, tier_id=tier.id, guest_id=guests[3].id))
        await s.commit()
    await make_booking(party, guests[0], status=BookingStatus.confirmed, quantity=2)
    await make_booking(party, guests[1], status=BookingStatus.pending_payment)  # not a booking yet
    await client.post(
        f"{BASE}/parties/{party.id}/messages",
        headers=auth(guests[2]),
        json={"body": "Is there parking?"},
    )
    out = (await client.get(f"{BASE}/host/parties/{party.id}/insights", headers=auth(host))).json()
    assert (
        out["saves"],
        out["questions"],
        out["bookings"],
        out["seats_sold"],
        out["waitlist"],
    ) == (3, 1, 1, 2, 1)
    assert out["conversion_percent"] == 0.0  # no views recorded yet: no division by zero
    assert any("photos" in t for t in out["tips"]) and any("saved" in t for t in out["tips"])


async def test_conversion_and_the_look_but_do_not_book_tip(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=5))
    async with SessionLocal() as s:
        s.add(PartyDayViews(party_id=party.id, day=NOW.date(), views=40))
        await s.commit()
    out = (await client.get(f"{BASE}/host/parties/{party.id}/insights", headers=auth(host))).json()
    assert out["views"] == 40 and any("nobody has booked" in t for t in out["tips"])
    await make_booking(party, await make_user(), status=BookingStatus.confirmed)
    out = (await client.get(f"{BASE}/host/parties/{party.id}/insights", headers=auth(host))).json()
    assert out["conversion_percent"] == 2.5 and not any(
        "nobody has booked" in t for t in out["tips"]
    )


async def test_only_the_host_sees_a_partys_insights(client, freeze_time):
    freeze_time(NOW)
    host, other = await make_user(), await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=5))
    assert (
        await client.get(f"{BASE}/host/parties/{party.id}/insights", headers=auth(other))
    ).status_code in (403, 404)
    assert (await client.get(f"{BASE}/host/parties/{party.id}/insights")).status_code == 401
