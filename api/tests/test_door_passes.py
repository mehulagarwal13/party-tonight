"""Door links: a friend can check guests in to one party and do nothing else."""

from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.scan_pass import ScanPass
from app.services.tickets import make_ticket_token

NOW = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)
BASE = "/api/v1"


async def party_with_ticket(freeze_time, host=None):
    freeze_time(NOW)
    host = host or await make_user()
    party = await make_party(
        host, start_at=NOW - timedelta(minutes=30), end_at=NOW + timedelta(hours=4)
    )
    guest = await make_user()
    booking = await make_booking(party, guest, status=BookingStatus.confirmed)
    return host, party, booking


async def new_pass(client, host, party, label="Riya at the gate"):
    r = await client.post(
        f"{BASE}/host/parties/{party.id}/scan-passes", headers=auth(host), json={"label": label}
    )
    assert r.status_code == 201, r.text
    return r.json()


def door(token):
    return {"X-Door-Pass": token}


async def test_a_friend_with_the_link_can_check_a_guest_in_and_see_the_count(client, freeze_time):
    host, party, booking = await party_with_ticket(freeze_time)
    made = await new_pass(client, host, party)
    info = (await client.get(f"{BASE}/door/me", headers=door(made["token"]))).json()
    assert info["party_title"] == party.title and info["label"] == "Riya at the gate"
    assert (info["checked_in"], info["expected"]) == (0, 1)
    r = await client.post(
        f"{BASE}/door/checkin",
        headers=door(made["token"]),
        json={"token": make_ticket_token(booking.id)},
    )
    assert r.status_code == 200 and r.json()["guest_first_name"]
    again = await client.post(
        f"{BASE}/door/checkin",
        headers=door(made["token"]),
        json={"token": make_ticket_token(booking.id)},
    )
    assert again.status_code == 409 and again.json()["code"] == "already_checked_in"
    assert (await client.get(f"{BASE}/door/me", headers=door(made["token"]))).json()[
        "checked_in"
    ] == 1
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).status == BookingStatus.checked_in  # type: ignore[union-attr]
        row = (await s.scalars(select(ScanPass))).one()
        assert row.uses >= 3 and row.last_used_at is not None
        assert (
            made["token"] not in row.token_hash and len(row.token_hash) == 64
        )  # only a hash is kept


async def test_a_door_link_works_for_its_own_party_only(client, freeze_time):
    host, party, _ = await party_with_ticket(freeze_time)
    other = await make_party(
        host, start_at=NOW - timedelta(minutes=30), end_at=NOW + timedelta(hours=4)
    )
    elsewhere = await make_booking(other, await make_user(), status=BookingStatus.confirmed)
    made = await new_pass(client, host, party)
    r = await client.post(
        f"{BASE}/door/checkin",
        headers=door(made["token"]),
        json={"token": make_ticket_token(elsewhere.id)},
    )
    assert r.status_code == 404 and r.json()["code"] == "invalid_ticket"
    forged = await client.post(
        f"{BASE}/door/checkin",
        headers=door(made["token"]),
        json={"token": f"{elsewhere.id}.deadbeef"},
    )
    assert forged.status_code == 400
    async with SessionLocal() as s:
        assert (await s.get(Booking, elsewhere.id)).status == BookingStatus.confirmed  # type: ignore[union-attr]


async def test_unknown_revoked_and_expired_links_all_get_the_same_refusal(client, freeze_time):
    host, party, _ = await party_with_ticket(freeze_time)
    made = await new_pass(client, host, party)
    assert (await client.get(f"{BASE}/door/me")).status_code == 401  # no secret at all
    assert (await client.get(f"{BASE}/door/me", headers=door("x" * 43))).status_code == 401
    revoked = await client.delete(
        f"{BASE}/host/parties/{party.id}/scan-passes/{made['id']}", headers=auth(host)
    )
    assert revoked.status_code == 204
    r = await client.get(f"{BASE}/door/me", headers=door(made["token"]))
    assert r.status_code == 401 and r.json()["code"] == "invalid_pass"
    second = await new_pass(client, host, party, "Sam")
    assert (await client.get(f"{BASE}/door/me", headers=door(second["token"]))).status_code == 200
    freeze_time(NOW + timedelta(hours=7))  # party ended 3 hours ago: past the 2 hour grace
    assert (await client.get(f"{BASE}/door/me", headers=door(second["token"]))).status_code == 401


async def test_only_the_hosts_own_party_and_at_most_five_active_links(client, freeze_time):
    host, party, _ = await party_with_ticket(freeze_time)
    stranger = await make_user()
    r = await client.post(
        f"{BASE}/host/parties/{party.id}/scan-passes",
        headers=auth(stranger),
        json={"label": "Sneaky"},
    )
    assert r.status_code in (403, 404)
    assert (
        await client.post(f"{BASE}/host/parties/{party.id}/scan-passes", json={"label": "Anon"})
    ).status_code == 401
    for i in range(5):
        await new_pass(client, host, party, f"Helper {i}")
    sixth = await client.post(
        f"{BASE}/host/parties/{party.id}/scan-passes",
        headers=auth(host),
        json={"label": "One more"},
    )
    assert sixth.status_code == 409 and sixth.json()["code"] == "too_many_passes"
    listing = (
        await client.get(f"{BASE}/host/parties/{party.id}/scan-passes", headers=auth(host))
    ).json()
    assert len(listing) == 5 and all(
        "token" not in x for x in listing
    )  # the secret is never listed again
    assert (
        await client.get(f"{BASE}/host/parties/{party.id}/scan-passes", headers=auth(stranger))
    ).status_code in (403, 404)


async def test_a_link_is_not_made_for_a_party_that_has_ended_or_is_not_live(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    ended = await make_party(
        host, start_at=NOW - timedelta(hours=8), end_at=NOW - timedelta(hours=4)
    )
    r = await client.post(
        f"{BASE}/host/parties/{ended.id}/scan-passes", headers=auth(host), json={"label": "Late"}
    )
    assert r.status_code == 409 and r.json()["code"] == "party_not_live"


async def test_the_door_link_cannot_do_anything_a_host_can(client, freeze_time):
    host, party, _ = await party_with_ticket(freeze_time)
    made = await new_pass(client, host, party)
    for path in ("/host/dashboard", f"/host/parties/{party.id}/guests", "/host/payouts", "/me"):
        r = await client.get(f"{BASE}{path}", headers=door(made["token"]))
        assert r.status_code == 401, path  # the pass is not a login
