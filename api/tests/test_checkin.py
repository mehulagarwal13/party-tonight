import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus
from app.services.tickets import make_ticket_token

NOW = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
START = NOW + timedelta(minutes=30)
SCAN = "/api/v1/host/checkin"


async def setup(
    freeze_time, *, status=BookingStatus.confirmed, party_status=PartyStatus.live, start=START
):
    freeze_time(NOW)
    host, guest = await make_user(), await make_user(username="asha_k")
    party = await make_party(
        host, status=party_status, start_at=start, tiers=[("Early bird", 50000, 20, 0)]
    )
    booking = await make_booking(party, guest, status=status, quantity=2)
    return host, guest, party, booking


async def scan(client, host, booking):
    return await client.post(
        SCAN, headers=auth(host), json={"token": make_ticket_token(booking.id)}
    )


async def row(booking) -> Booking:
    async with SessionLocal() as s:
        return (await s.scalars(select(Booking).where(Booking.id == booking.id))).one()


async def test_a_confirmed_guest_is_checked_in(client, freeze_time):
    host, _, _, booking = await setup(freeze_time)
    r = await scan(client, host, booking)
    assert r.status_code == 200
    body = r.json()
    assert (
        body["guest_first_name"] == "User"
        and body["quantity"] == 2
        and body["tier_name"] == "Early bird"
    )
    assert body["booking_id"] == str(booking.id) and body["guest_photo_url"] is None
    stored = await row(booking)
    assert stored.status == BookingStatus.checked_in and stored.checked_in_at == NOW


async def test_the_response_shows_nothing_private(client, freeze_time):
    host, _, _, booking = await setup(freeze_time)
    body = (await scan(client, host, booking)).json()
    assert set(body) == {
        "booking_id",
        "guest_first_name",
        "guest_photo_url",
        "quantity",
        "tier_name",
        "companions",
        "checked_in_at",
    }


async def test_a_ticket_cannot_be_used_twice(client, freeze_time):
    host, _, _, booking = await setup(freeze_time)
    assert (await scan(client, host, booking)).status_code == 200
    first_time = (await row(booking)).checked_in_at
    freeze_time(NOW + timedelta(minutes=5))
    again = await scan(client, host, booking)
    assert again.status_code == 409 and again.json()["code"] == "already_checked_in"
    assert "already checked in" in again.json()["message"]
    assert (await row(booking)).checked_in_at == first_time  # the first scan is untouched


async def test_two_scans_at_the_same_instant_give_exactly_one_success(client, freeze_time):
    host, _, _, booking = await setup(freeze_time)
    results = await asyncio.gather(*[scan(client, host, booking) for _ in range(6)])
    codes = sorted(r.status_code for r in results)
    assert codes == [200] + [409] * 5
    assert {r.json()["code"] for r in results if r.status_code == 409} == {"already_checked_in"}


async def test_forged_and_junk_tokens_are_rejected(client, freeze_time):
    host, _, _, booking = await setup(freeze_time)
    other = await make_booking(await make_party(host), await make_user())
    mac_of_other = make_ticket_token(other.id).split(".")[1]
    for token in (
        "garbage",
        "",
        f"{booking.id}.{'0' * 32}",
        f"{booking.id}.{mac_of_other}",
        f"{uuid.uuid4()}.abc",
    ):
        r = await client.post(SCAN, headers=auth(host), json={"token": token or " "})
        assert r.status_code in (400, 422), (token, r.text)
    r = await client.post(SCAN, headers=auth(host), json={"token": f"{booking.id}.{'0' * 32}"})
    assert r.status_code == 400 and r.json()["code"] == "invalid_ticket"
    assert (await row(booking)).status == BookingStatus.confirmed  # nothing was checked in


async def test_another_hosts_ticket_looks_like_a_missing_one(client, freeze_time):
    _, _, _, booking = await setup(freeze_time)
    stranger_host = await make_user()
    r = await scan(client, stranger_host, booking)
    assert r.status_code == 404 and r.json()["code"] == "invalid_ticket"
    unknown = await client.post(
        SCAN, headers=auth(stranger_host), json={"token": make_ticket_token(uuid.uuid4())}
    )
    assert unknown.status_code == 404 and unknown.json() == {
        **r.json(),
        "request_id": unknown.json()["request_id"],
    }
    assert (await row(booking)).status == BookingStatus.confirmed


async def test_scanning_needs_a_signed_in_host(client, freeze_time):
    _, _, _, booking = await setup(freeze_time)
    r = await client.post(SCAN, json={"token": make_ticket_token(booking.id)})
    assert r.status_code == 401


@pytest.mark.parametrize(
    "status",
    [
        BookingStatus.requested,
        BookingStatus.pending_payment,
        BookingStatus.expired,
        BookingStatus.rejected,
        BookingStatus.cancelled_by_guest,
        BookingStatus.cancelled_by_host,
        BookingStatus.completed,
        BookingStatus.refunded,
    ],
)
async def test_only_confirmed_bookings_can_check_in(client, freeze_time, status):
    host, _, _, booking = await setup(freeze_time, status=status)
    r = await scan(client, host, booking)
    assert r.status_code == 409 and r.json()["code"] == "not_confirmed"
    assert (await row(booking)).status == status


async def test_check_in_window(client, freeze_time):
    host, _, party, booking = await setup(freeze_time, start=NOW + timedelta(hours=3))
    r = await scan(client, host, booking)  # start is 3 h away; doors open 2 h before
    assert r.status_code == 409 and r.json()["code"] == "too_early"
    freeze_time(party.start_at - timedelta(hours=2) - timedelta(seconds=1))
    assert (await scan(client, host, booking)).json()["code"] == "too_early"
    freeze_time(party.start_at - timedelta(hours=2))  # exactly when doors open
    assert (await scan(client, host, booking)).status_code == 200
    # a second ticket after the party has ended
    late_guest = await make_user()
    late = await make_booking(party, late_guest)
    freeze_time(party.end_at + timedelta(seconds=1))
    r = await scan(client, host, late)
    assert r.status_code == 409 and r.json()["code"] == "ended"
    freeze_time(party.end_at)  # the last second still counts
    assert (await scan(client, host, late)).status_code == 200


@pytest.mark.parametrize(
    "party_status", [PartyStatus.cancelled, PartyStatus.in_review, PartyStatus.completed]
)
async def test_only_a_live_party_checks_guests_in(client, freeze_time, party_status):
    host, _, _, booking = await setup(freeze_time, party_status=party_status)
    r = await scan(client, host, booking)
    assert r.status_code == 409 and r.json()["code"] == "party_not_live"


# ---------- manual check-in from the guest list ----------


async def test_manual_check_in_follows_the_same_rules(client, freeze_time):
    host, _, party, booking = await setup(freeze_time)
    url = f"/api/v1/host/parties/{party.id}/bookings/{booking.id}/check-in"
    assert (await client.post(url, headers=auth(host))).status_code == 200
    again = await client.post(url, headers=auth(host))
    assert again.status_code == 409 and again.json()["code"] == "already_checked_in"


async def test_manual_check_in_cannot_cross_parties_or_hosts(client, freeze_time):
    host, _, party, booking = await setup(freeze_time)
    other_party = await make_party(host)
    wrong_party = await client.post(
        f"/api/v1/host/parties/{other_party.id}/bookings/{booking.id}/check-in", headers=auth(host)
    )
    assert wrong_party.status_code == 404
    stranger = await make_user()
    wrong_host = await client.post(
        f"/api/v1/host/parties/{party.id}/bookings/{booking.id}/check-in", headers=auth(stranger)
    )
    assert wrong_host.status_code == 404
    missing = await client.post(
        f"/api/v1/host/parties/{party.id}/bookings/{uuid.uuid4()}/check-in", headers=auth(host)
    )
    assert missing.status_code == 404
    assert (await row(booking)).status == BookingStatus.confirmed


# ---------- summary for the scanner counter ----------


async def test_summary_counts_people_not_bookings(client, freeze_time):
    host, _, party, _ = await setup(freeze_time)  # one confirmed booking for 2 people
    await make_booking(party, await make_user(), status=BookingStatus.checked_in, quantity=3)
    for status in (
        BookingStatus.pending_payment,
        BookingStatus.requested,
        BookingStatus.expired,
        BookingStatus.cancelled_by_guest,
    ):
        await make_booking(party, await make_user(), status=status, quantity=4)  # never counted
    r = await client.get(f"/api/v1/host/parties/{party.id}/checkin-summary", headers=auth(host))
    assert r.status_code == 200 and r.json() == {"checked_in": 3, "expected": 5}


async def test_summary_follows_check_ins_and_is_private(client, freeze_time):
    host, _, party, booking = await setup(freeze_time)
    url = f"/api/v1/host/parties/{party.id}/checkin-summary"
    assert (await client.get(url, headers=auth(host))).json() == {"checked_in": 0, "expected": 2}
    await scan(client, host, booking)
    assert (await client.get(url, headers=auth(host))).json() == {"checked_in": 2, "expected": 2}
    assert (
        await client.get(url, headers=auth(await make_user()))
    ).status_code == 404  # another host
    assert (await client.get(url)).status_code == 401
    assert (
        await client.get(f"/api/v1/host/parties/{uuid.uuid4()}/checkin-summary", headers=auth(host))
    ).status_code == 404
