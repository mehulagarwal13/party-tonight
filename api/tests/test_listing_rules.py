import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from factories.bookings import make_booking
from factories.images import png
from factories.users import auth, make_user
from test_parties import API, FUTURE, basics, complete_draft, submit

from app.core.db import SessionLocal
from app.core.timewin import IST
from app.models.enums import BookingStatus, PartyStatus
from app.models.party import Party


async def trusted_host():
    """A host with a past successful party, so their listings go live without review."""
    u = await make_user()
    async with SessionLocal() as s:
        s.add(Party(host_id=u.id, title="Old", status=PartyStatus.completed))
        await s.commit()
    return u


async def live_party(client, host, **over):
    pid = await complete_draft(client, host, **over)
    r = await submit(client, host, pid)
    assert r.status_code == 200 and r.json()["party"]["status"] == "live", r.text
    return pid


async def book(pid, status=BookingStatus.confirmed):
    return await make_booking(SimpleNamespace(id=uuid.UUID(pid)), await make_user(), status=status)  # type: ignore[arg-type]


async def patch(client, host, pid, **body):
    return await client.patch(f"{API}/{pid}", headers=auth(host), json=body)


# ---------- submit validation ----------


async def test_description_length_rule(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    await patch(client, u, pid, description="Too short for a listing.")
    r = await submit(client, u, pid)
    assert r.status_code == 422 and "description" in r.json()["fields"]
    assert (
        await patch(client, u, pid, description="x" * 1001)
    ).status_code == 422  # rejected on save
    await patch(client, u, pid, description="y" * 100)  # exactly 100 is fine
    assert (await submit(client, u, pid)).status_code == 200


async def test_vibe_tags_must_be_known_and_between_one_and_five(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    for bad in (["not-a-vibe"], ["chill", "techno", "games", "karaoke", "dance", "lo-fi"]):
        r = await patch(client, u, pid, vibe_tags=bad)
        assert r.status_code == 422 and "vibe_tags" in r.json()["fields"], bad
    assert (await patch(client, u, pid, vibe_tags=["chill", "chill", "dance"])).json()[
        "vibe_tags"
    ] == ["chill", "dance"]  # no repeats
    await patch(client, u, pid, vibe_tags=[])
    r = await submit(client, u, pid)
    assert r.status_code == 422 and "vibe_tags" in r.json()["fields"]


async def test_start_must_be_two_hours_away_to_submit(client, freeze_time):
    u = await make_user()
    pid = await complete_draft(client, u)
    start = FUTURE
    freeze_time(start - timedelta(hours=2) + timedelta(seconds=1))  # one second too late
    assert "start_at" in (await submit(client, u, pid)).json()["fields"]
    freeze_time(start - timedelta(hours=2))  # exactly two hours: allowed
    assert (await submit(client, u, pid)).status_code == 200


@pytest.mark.parametrize(
    "alcohol,min_age,ok",
    [
        ("none", 18, True),
        ("byob", 18, False),
        ("byob", 21, True),
        ("licensed_venue", 21, False),
        ("licensed_venue", 25, True),
    ],
)
async def test_minimum_age_must_match_the_alcohol_policy(client, alcohol, min_age, ok):
    u = await make_user()
    pid = await complete_draft(client, u)
    await patch(client, u, pid, alcohol_policy=alcohol, min_age=min_age)
    r = await submit(client, u, pid)
    assert (r.status_code == 200) is ok
    if not ok:
        assert "min_age" in r.json()["fields"]


async def test_declarations_must_be_accepted(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    for body in ({}, {"declarations": False}):
        r = await client.post(f"{API}/{pid}/submit", headers=auth(u), json=body)
        assert r.status_code == 422 and "declarations" in r.json()["fields"]
    ok = await submit(client, u, pid)
    assert ok.status_code == 200 and ok.json()["party"]["declarations_accepted"] is True


async def test_a_late_finish_is_a_warning_not_an_error(client):
    u = await make_user()
    day = (datetime.now(IST) + timedelta(days=10)).replace(
        hour=22, minute=0, second=0, microsecond=0
    )
    pid = await complete_draft(
        client,
        u,
        start_at=day.astimezone(UTC).isoformat(),
        end_at=(day + timedelta(hours=4, minutes=30)).astimezone(UTC).isoformat(),
    )
    r = await submit(client, u, pid)  # ends 02:30 IST
    assert (
        r.status_code == 200
        and len(r.json()["warnings"]) == 1
        and "1 AM" in r.json()["warnings"][0]
    )


# ---------- editing a live listing ----------


async def test_a_live_listing_with_no_bookings_can_be_changed_freely(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    later = (FUTURE + timedelta(days=1)).isoformat()
    r = await patch(
        client,
        u,
        pid,
        title="Renamed",
        start_at=later,
        end_at=(FUTURE + timedelta(days=1, hours=4)).isoformat(),
    )
    assert (
        r.status_code == 200 and r.json()["title"] == "Renamed" and r.json()["locked_fields"] == []
    )


async def test_locked_fields_reject_changes_once_a_guest_has_booked(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    await book(pid)
    r = await patch(
        client,
        u,
        pid,
        title="Sneaky rename",
        min_age=21,
        full_address="Somewhere else",
        description="y" * 120,
    )
    assert r.status_code == 409 and r.json()["code"] == "field_locked"
    assert set(r.json()["fields"]) == {"title", "min_age", "full_address"}
    got = (await client.get(f"{API}/{pid}", headers=auth(u))).json()
    assert (
        got["title"] != "Sneaky rename" and got["description"] != "y" * 120
    )  # nothing was applied at all


@pytest.mark.parametrize(
    "status",
    [
        BookingStatus.requested,
        BookingStatus.pending_payment,
        BookingStatus.confirmed,
        BookingStatus.checked_in,
    ],
)
async def test_any_active_booking_locks_the_listing(client, status):
    u = await trusted_host()
    pid = await live_party(client, u)
    await book(pid, status)
    assert (await patch(client, u, pid, title="New")).status_code == 409


@pytest.mark.parametrize(
    "status", [BookingStatus.expired, BookingStatus.cancelled_by_guest, BookingStatus.rejected]
)
async def test_finished_bookings_do_not_lock_the_listing(client, status):
    u = await trusted_host()
    pid = await live_party(client, u)
    await book(pid, status)
    assert (await patch(client, u, pid, title="New")).status_code == 200


async def test_always_editable_fields_and_unchanged_values_pass_after_sales(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    await book(pid)
    same = (await client.get(f"{API}/{pid}", headers=auth(u))).json()
    r = await patch(
        client,
        u,
        pid,
        title=same["title"],
        start_at=same["start_at"],
        description="z" * 150,
        vibe_tags=["techno"],
        rules=["Quiet after 10 PM"],
        dress_code="Cosy",
        playlist_url="https://open.spotify.com/x",
        address_notes="Gate 2",
    )
    assert r.status_code == 200, r.text
    assert r.json()["description"] == "z" * 150 and r.json()["vibe_tags"] == ["techno"]
    assert set(r.json()["locked_fields"]) >= {
        "title",
        "start_at",
        "end_at",
        "full_address",
        "min_age",
        "cancellation_policy",
    }


async def test_a_live_listing_cannot_be_edited_into_an_invalid_state(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    r = await patch(client, u, pid, description="too short")
    assert r.status_code == 422 and "description" in r.json()["fields"]
    assert (await client.get(f"{API}/{pid}", headers=auth(u))).json()[
        "description"
    ] != "too short"  # rolled back
    r = await patch(
        client,
        u,
        pid,
        start_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
        end_at=(datetime.now(UTC) - timedelta(hours=20)).isoformat(),
    )
    assert r.status_code == 422 and "start_at" in r.json()["fields"]


async def test_a_listing_in_review_is_still_read_only(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    await submit(client, u, pid)
    assert (await patch(client, u, pid, title="x")).status_code == 409


# ---------- tickets on a live listing ----------


async def test_ticket_rules_on_a_live_listing(client):
    u = await trusted_host()
    pid = await live_party(client, u, capacity=40)
    tier_id = (await client.get(f"{API}/{pid}", headers=auth(u))).json()["tiers"][0]["id"]
    # more seats can always be added, and an unbooked ticket can be repriced
    r = await client.post(
        f"{API}/{pid}/tiers",
        headers=auth(u),
        json={"name": "Late", "price_paise": 90000, "quantity": 10},
    )
    assert r.status_code == 201 and len(r.json()["tiers"]) == 2
    await book(pid)
    tiers = (await client.get(f"{API}/{pid}", headers=auth(u))).json()["tiers"]
    booked = next(t for t in tiers if t["id"] == tier_id)
    other = next(t for t in tiers if t["id"] != tier_id)
    assert booked["has_bookings"] is True and other["has_bookings"] is False
    price = await client.patch(
        f"{API}/{pid}/tiers/{tier_id}", headers=auth(u), json={"price_paise": 1}
    )
    assert price.status_code == 409 and price.json()["code"] == "field_locked"
    same = await client.patch(
        f"{API}/{pid}/tiers/{tier_id}",
        headers=auth(u),
        json={"price_paise": booked["price_paise"], "name": "Renamed"},
    )
    assert same.status_code == 200  # unchanged price and a rename are fine
    assert (await client.delete(f"{API}/{pid}/tiers/{tier_id}", headers=auth(u))).status_code == 409
    assert (
        await client.patch(
            f"{API}/{pid}/tiers/{other['id']}", headers=auth(u), json={"price_paise": 100}
        )
    ).status_code == 200
    assert (
        await client.delete(f"{API}/{pid}/tiers/{other['id']}", headers=auth(u))
    ).status_code == 200


async def test_a_live_party_keeps_at_least_one_ticket_type(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    tier_id = (await client.get(f"{API}/{pid}", headers=auth(u))).json()["tiers"][0]["id"]
    r = await client.delete(f"{API}/{pid}/tiers/{tier_id}", headers=auth(u))
    assert r.status_code == 422 and r.json()["code"] == "last_tier"


async def test_quantity_cannot_drop_below_what_is_already_committed(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    t = (await client.get(f"{API}/{pid}", headers=auth(u))).json()["tiers"][0]
    from sqlalchemy import update

    from app.models.party import TicketTier

    async with SessionLocal() as s:
        await s.execute(
            update(TicketTier).where(TicketTier.id == uuid.UUID(t["id"])).values(sold=5, held=2)
        )
        await s.commit()
    await book(pid)
    r = await client.patch(f"{API}/{pid}/tiers/{t['id']}", headers=auth(u), json={"quantity": 6})
    assert r.status_code == 422 and "quantity" in r.json()["fields"]
    assert (
        await client.patch(f"{API}/{pid}/tiers/{t['id']}", headers=auth(u), json={"quantity": 7})
    ).status_code == 200


# ---------- photos ----------


async def test_photos_can_change_on_a_live_listing_but_one_must_stay(client):
    u = await trusted_host()
    pid = await live_party(client, u)
    await book(pid)  # even with guests booked, photos stay editable
    r = await client.post(
        f"{API}/{pid}/photos",
        headers=auth(u),
        files={"file": ("b.png", png((300, 300)), "image/png")},
    )
    assert r.status_code == 201 and len(r.json()["photos"]) == 2
    first, second = r.json()["photos"]
    assert (
        await client.delete(f"{API}/{pid}/photos/{first['id']}", headers=auth(u))
    ).status_code == 200
    last = await client.delete(f"{API}/{pid}/photos/{second['id']}", headers=auth(u))
    assert last.status_code == 422 and last.json()["code"] == "last_photo"


async def test_photo_order_can_be_changed(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics())).json()["id"]
    for _ in range(3):
        await client.post(
            f"{API}/{pid}/photos",
            headers=auth(u),
            files={"file": ("a.png", png((200, 200)), "image/png")},
        )
    ids = [p["id"] for p in (await client.get(f"{API}/{pid}", headers=auth(u))).json()["photos"]]
    new_order = [ids[2], ids[0], ids[1]]
    r = await client.patch(
        f"{API}/{pid}/photos/order", headers=auth(u), json={"photo_ids": new_order}
    )
    assert r.status_code == 200 and [p["id"] for p in r.json()["photos"]] == new_order
    for bad in (ids[:2], ids + [ids[0]], [ids[0], ids[0], ids[1]], [str(uuid.uuid4())] + ids[:2]):
        assert (
            await client.patch(
                f"{API}/{pid}/photos/order", headers=auth(u), json={"photo_ids": bad}
            )
        ).status_code == 422
    stranger = await make_user()
    assert (
        await client.patch(
            f"{API}/{pid}/photos/order", headers=auth(stranger), json={"photo_ids": new_order}
        )
    ).status_code == 404
    assert [
        p["id"] for p in (await client.get(f"{API}/{pid}", headers=auth(u))).json()["photos"]
    ] == new_order  # untouched by the failures
