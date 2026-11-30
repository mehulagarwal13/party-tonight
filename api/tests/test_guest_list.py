import uuid
from datetime import date

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.services import bookings

ROW_KEYS = {
    "booking_id",
    "first_name",
    "photo_url",
    "age_range",
    "quantity",
    "status",
    "tier_name",
    "companions",  # names the guest chose to give for their other seats
    "request_note",
    "checked_in_at",
    "stats",
}


async def world():
    host = await make_user()
    party = await make_party(host)
    people = {}
    for name, status, qty in [
        ("Asha Kapoor", BookingStatus.confirmed, 2),
        ("Ravi Menon", BookingStatus.requested, 1),
        ("Meera Iyer", BookingStatus.checked_in, 1),
        ("Kabir Khanna", BookingStatus.pending_payment, 1),
        ("Zoya Ali", BookingStatus.expired, 1),
        ("Tara Nair", BookingStatus.cancelled_by_guest, 1),
        ("Vikram Singh", BookingStatus.rejected, 1),
    ]:
        guest = await make_user(username=name.split()[0].lower())
        async with SessionLocal() as s:
            from app.models.profile import Profile

            (await s.get(Profile, guest.id)).full_name = name  # type: ignore[union-attr]
            await s.commit()
        people[name] = await make_booking(party, guest, status=status, quantity=qty)
    return host, party, people


def keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from keys(v)


async def test_list_shows_active_guests_with_counts_and_no_private_data(client):
    host, party, _ = await world()
    r = await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(host))
    assert r.status_code == 200
    body = r.json()
    assert body["counts"] == {"requested": 1, "pending_payment": 1, "confirmed": 1, "checked_in": 1}
    assert sorted(g["first_name"] for g in body["guests"]) == [
        "Asha",
        "Kabir",
        "Meera",
        "Ravi",
    ]  # expired etc. are hidden
    assert all(set(g) == ROW_KEYS for g in body["guests"])
    banned = {
        "email",
        "phone",
        "full_name",
        "dob",
        "username",
        "user_id",
        "guest_id",
        "address",
        "full_address",
    }
    assert not banned & set(keys(body))
    for secret in ("Kapoor", "Menon", "@example.com"):
        assert secret not in r.text  # surnames and emails never leave the server


async def test_status_filter_and_first_name_search(client):
    host, party, _ = await world()
    url = f"/api/v1/host/parties/{party.id}/guests"
    only = (await client.get(url, headers=auth(host), params={"status": "requested"})).json()
    assert [g["first_name"] for g in only["guests"]] == ["Ravi"] and only["counts"][
        "confirmed"
    ] == 1  # counts ignore the filter
    assert [
        g["first_name"]
        for g in (await client.get(url, headers=auth(host), params={"q": "as"})).json()["guests"]
    ] == ["Asha"]
    assert (await client.get(url, headers=auth(host), params={"q": "ASHA"})).json()["guests"][0][
        "first_name"
    ] == "Asha"
    assert (await client.get(url, headers=auth(host), params={"q": "kapoor"})).json()[
        "guests"
    ] == []  # surnames cannot be probed
    assert (await client.get(url, headers=auth(host), params={"q": "%"})).json()[
        "guests"
    ] == []  # not a wildcard
    assert (
        await client.get(url, headers=auth(host), params={"status": "expired"})
    ).status_code == 200
    assert (
        await client.get(url, headers=auth(host), params={"status": "nonsense"})
    ).status_code == 422


async def test_age_range_instead_of_age(client):
    host = await make_user()
    party = await make_party(host)
    young = await make_user(dob=date(2005, 1, 1))
    await make_booking(party, young)
    guests = (
        await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(host))
    ).json()["guests"]
    assert guests[0]["age_range"] in {"18-21", "22-25"}


async def test_only_the_parties_host_can_see_the_list(client):
    host, party, _ = await world()
    url = f"/api/v1/host/parties/{party.id}/guests"
    assert (await client.get(url, headers=auth(await make_user()))).status_code == 404
    assert (await client.get(url)).status_code == 401
    assert (
        await client.get(f"/api/v1/host/parties/{uuid.uuid4()}/guests", headers=auth(host))
    ).status_code == 404


# ---------- approve / reject ----------


@pytest.fixture
def decisions(monkeypatch):
    calls: list[tuple[str, uuid.UUID, uuid.UUID]] = []

    def fake(kind, new_status):
        async def run(session, booking_id, host_id):
            calls.append((kind, booking_id, host_id))
            b = await session.get(Booking, booking_id)
            b.status = new_status
            await session.flush()
            return b

        return run

    monkeypatch.setattr(bookings, "approve_request", fake("approve", BookingStatus.pending_payment))
    monkeypatch.setattr(bookings, "reject_request", fake("reject", BookingStatus.rejected))
    return calls


async def test_host_approves_and_rejects_requests(client, decisions):
    host, party, people = await world()
    asked = people["Ravi Menon"]
    r = await client.post(f"/api/v1/host/bookings/{asked.id}/approve", headers=auth(host))
    assert r.status_code == 200 and r.json() == {
        "booking_id": str(asked.id),
        "status": "pending_payment",
    }
    assert decisions == [("approve", asked.id, host.id)]  # the guest-side contract did the work
    other = await make_booking(party, await make_user(), status=BookingStatus.requested)
    r = await client.post(f"/api/v1/host/bookings/{other.id}/reject", headers=auth(host))
    assert r.json()["status"] == "rejected" and decisions[-1][0] == "reject"


async def test_only_pending_requests_can_be_decided(client, decisions):
    host, _, people = await world()
    for name in ("Asha Kapoor", "Meera Iyer", "Kabir Khanna", "Zoya Ali"):
        for action in ("approve", "reject"):
            r = await client.post(
                f"/api/v1/host/bookings/{people[name].id}/{action}", headers=auth(host)
            )
            assert r.status_code == 409 and r.json()["code"] == "not_a_request"
    assert decisions == []  # the contract was never reached


async def test_another_host_cannot_decide_my_requests(client, decisions):
    host, _, people = await world()
    stranger = await make_user()
    asked = people["Ravi Menon"]
    for action in ("approve", "reject"):
        assert (
            await client.post(f"/api/v1/host/bookings/{asked.id}/{action}", headers=auth(stranger))
        ).status_code == 404
    assert (
        await client.post(f"/api/v1/host/bookings/{uuid.uuid4()}/approve", headers=auth(host))
    ).status_code == 404
    assert (await client.post(f"/api/v1/host/bookings/{asked.id}/approve")).status_code == 401
    assert decisions == []
    async with SessionLocal() as s:
        assert (
            await s.scalars(select(Booking).where(Booking.id == asked.id))
        ).one().status == BookingStatus.requested
