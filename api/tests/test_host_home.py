from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user

from app.core.db import SessionLocal
from app.models.announcement import Announcement
from app.models.enums import BookingStatus, PartyStatus, PayoutStatus
from app.models.host_account import HostAccount
from app.models.payout import Payout
from app.services.host_trust import PAYOUT_DELAY_NEW

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
URL = "/api/v1/host/home"


async def test_money_is_split_into_paid_waiting_and_upcoming(client, freeze_time):
    freeze_time(NOW)
    host = await make_user(is_host=True, verified=True)
    old = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=20),
        tiers=[("R", 100000, 10, 0)],
    )
    await make_booking(old, await make_user(), status=BookingStatus.completed)
    recent = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=2),
        tiers=[("R", 60000, 10, 0)],
    )
    await make_booking(recent, await make_user(), status=BookingStatus.completed, quantity=2)
    soon = await make_party(host, start_at=NOW + timedelta(days=9), tiers=[("R", 20000, 10, 0)])
    await make_booking(soon, await make_user(), status=BookingStatus.confirmed)
    async with SessionLocal() as s:
        s.add(
            Payout(
                party_id=old.id,
                host_id=host.id,
                amount_paise=100000,
                status=PayoutStatus.paid,
                release_after=NOW - timedelta(days=15),
            )
        )
        await s.commit()

    body = (await client.get(URL, headers=auth(host))).json()
    assert body["paid_paise"] == 100000
    assert body["waiting_paise"] == 120000  # the recent party has no payout row yet
    assert body["upcoming_paise"] == 20000
    assert body["month_paise"] == 120000 + 20000  # December: the recent and the upcoming party
    nxt = body["next_payout"]
    assert nxt["amount_paise"] == 120000 and nxt["status"] == "expected"
    assert (
        datetime.fromisoformat(nxt["on"]).replace(tzinfo=UTC)
        == recent.end_at.replace(tzinfo=UTC) + PAYOUT_DELAY_NEW
    )
    assert [b["title"] for b in body["recent"]] == [
        old.title,
        recent.title,
    ]  # oldest first, started only
    assert body["trust"] == {"trusted": False, "qualifying": 0, "needed": 2}


async def test_attention_lists_requests_door_updates_and_a_missing_upi(client, freeze_time):
    freeze_time(NOW)
    host = await make_user(is_host=True, verified=True)
    tonight = await make_party(host, start_at=NOW + timedelta(hours=3), tiers=[("R", 10000, 10, 0)])
    this_week = await make_party(host, start_at=NOW + timedelta(days=2))
    told = await make_party(host, start_at=NOW + timedelta(days=1))
    far = await make_party(host, start_at=NOW + timedelta(days=30))
    await make_booking(tonight, await make_user(), status=BookingStatus.requested)
    await make_booking(tonight, await make_user(), status=BookingStatus.requested)
    await make_booking(far, await make_user(), status=BookingStatus.confirmed)
    async with SessionLocal() as s:
        s.add(Announcement(party_id=told.id, author_id=host.id, text="Doors at seven"))
        await s.commit()

    items = (await client.get(URL, headers=auth(host))).json()["attention"]
    got = {(i["kind"], i["party_id"]): i for i in items}
    assert got[("requests", str(tonight.id))]["count"] == 2
    assert ("scan", str(tonight.id)) in got  # the door opens in 3 hours
    assert ("announce", str(this_week.id)) in got
    assert ("announce", str(told.id)) not in got and ("announce", str(far.id)) not in got
    assert ("payout_handle", None) in got and got[("payout_handle", None)]["to"] == "/verify"

    async with SessionLocal() as s:
        s.add(HostAccount(user_id=host.id, payout_handle="host@upi"))
        await s.commit()
    items = (await client.get(URL, headers=auth(host))).json()["attention"]
    assert all(i["kind"] != "payout_handle" for i in items)


async def test_a_new_host_with_nothing_yet_gets_an_empty_home(client):
    host = await make_user(is_host=True, verified=True)
    body = (await client.get(URL, headers=auth(host))).json()
    assert body["recent"] == [] and body["next_payout"] is None and body["attention"] == []
    assert (await client.get(URL)).status_code == 401
