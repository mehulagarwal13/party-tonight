from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user

from app.models.enums import BookingStatus, PartyStatus
from app.services.pricing import host_net

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
URL = "/api/v1/host/dashboard"


async def test_totals_match_a_hand_calculated_example(client, freeze_time):
    freeze_time(NOW)
    host = await make_user(strikes=1)
    upcoming = await make_party(
        host, start_at=NOW + timedelta(days=3), capacity=20, tiers=[("Regular", 50000, 20, 0)]
    )
    # Rs 500 tickets, 5% commission:  qty 2 -> 1000 - 50 = 950; qty 1 -> 500 - 25 = 475 (x2)
    await make_booking(
        upcoming, await make_user(), status=BookingStatus.confirmed, quantity=2, commission_bps=500
    )
    await make_booking(
        upcoming, await make_user(), status=BookingStatus.checked_in, commission_bps=500
    )
    await make_booking(
        upcoming, await make_user(), status=BookingStatus.completed, commission_bps=500
    )
    for ignored in (
        BookingStatus.pending_payment,
        BookingStatus.requested,
        BookingStatus.expired,
        BookingStatus.cancelled_by_guest,
        BookingStatus.cancelled_by_host,
        BookingStatus.rejected,
    ):
        await make_booking(upcoming, await make_user(), status=ignored, commission_bps=500)
    past = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=5),
        tiers=[("Regular", 30000, 10, 0)],
    )
    await make_booking(
        past, await make_user(), status=BookingStatus.completed, quantity=3
    )  # no commission: Rs 900 gross and net
    await make_party(host, status=PartyStatus.draft)  # drafts are not shown

    body = (await client.get(URL, headers=auth(host))).json()
    assert body["totals"] == {
        "live_parties": 1, "upcoming_parties": 1, "seats_sold": 7,
        "gross_paise": 100000 + 50000 + 50000 + 90000, "expected_payout_paise": 95000 + 47500 + 47500 + 90000,
        "strikes": 1,
    }  # fmt: skip
    rows = {r["id"]: r for r in body["parties"]}
    assert len(rows) == 2 and str(upcoming.id) in rows
    mine = rows[str(upcoming.id)]
    assert (
        mine["seats_sold"],
        mine["gross_paise"],
        mine["expected_payout_paise"],
        mine["capacity"],
    ) == (4, 200000, 190000, 20)
    assert body["parties"][0]["id"] == str(upcoming.id)  # newest first


async def test_the_numbers_come_from_bookings_not_tier_counters(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(days=1), tiers=[("Regular", 50000, 20, 15)]
    )  # counters say 15 sold
    await make_booking(party, await make_user(), status=BookingStatus.confirmed)
    t = (await client.get(URL, headers=auth(host))).json()["totals"]
    assert (
        t["seats_sold"] == 1 and t["gross_paise"] == 50000
    )  # one real booking, whatever the counter says


async def test_rounding_is_per_booking_like_the_quote(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=1), tiers=[("Odd", 99, 20, 0)])
    for _ in range(3):
        await make_booking(
            party, await make_user(), commission_bps=500
        )  # 99 paise: commission 4.95 -> 5, net 94
    t = (await client.get(URL, headers=auth(host))).json()["totals"]
    assert t["expected_payout_paise"] == 3 * host_net(99, 500) == 282


async def test_another_hosts_data_never_appears(client, freeze_time):
    freeze_time(NOW)
    me, other = await make_user(), await make_user()
    theirs = await make_party(other, start_at=NOW + timedelta(days=1))
    await make_booking(theirs, await make_user())
    body = (await client.get(URL, headers=auth(me))).json()
    assert (
        body["parties"] == []
        and body["totals"]["gross_paise"] == 0
        and body["totals"]["seats_sold"] == 0
    )


async def test_an_empty_dashboard_and_login_required(client):
    host = await make_user()
    body = (await client.get(URL, headers=auth(host))).json()
    assert body["totals"] == {
        "live_parties": 0,
        "upcoming_parties": 0,
        "seats_sold": 0,
        "gross_paise": 0,
        "expected_payout_paise": 0,
        "strikes": 0,
    }
    assert (await client.get(URL)).status_code == 401
