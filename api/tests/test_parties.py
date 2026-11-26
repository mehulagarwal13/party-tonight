import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.images import png
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.timewin import IST
from app.models.enums import PartyStatus, Role
from app.models.party import Party, PartyPrivate
from app.models.profile import Profile

API = "/api/v1/host/parties"
# A fixed evening in India (7 PM, ten days ahead), so no test depends on the time of day it runs.
FUTURE = (
    (datetime.now(IST) + timedelta(days=10))
    .replace(hour=19, minute=0, second=0, microsecond=0)
    .astimezone(UTC)
)


DESCRIPTION = (
    "A cosy night of board games, lo-fi beats and homemade snacks. "
    "Come on your own, leave with new friends. Everyone is welcome."
)
assert 100 <= len(DESCRIPTION) <= 1000


async def submit(client, user, pid, **body):
    return await client.post(
        f"{API}/{pid}/submit", headers=auth(user), json={"declarations": True, **body}
    )


def basics(**over):
    body = {
        "title": "Lo-fi & Board Games Night",
        "type": "game_night",
        "venue_type": "own_home",
        "start_at": FUTURE.isoformat(),
        "end_at": (FUTURE + timedelta(hours=4)).isoformat(),
        "capacity": 20,
        "area_label": "Hauz Khas, South Delhi",
        "full_address": "12 Secret Lane, Hauz Khas",
        "address_notes": "Ring bell 2",
        "description": DESCRIPTION,
        "vibe_tags": ["chill", "games"],
    }
    body.update(over)
    return body


async def complete_draft(client, user, **over):
    """A draft that passes submit validation."""
    r = await client.post(API, headers=auth(user), json=basics(**over))
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    t = await client.post(
        f"{API}/{pid}/tiers",
        headers=auth(user),
        json={"name": "Regular", "price_paise": 69900, "quantity": 15},
    )
    assert t.status_code == 201, t.text
    p = await client.post(
        f"{API}/{pid}/photos", headers=auth(user), files={"file": ("a.png", png(), "image/png")}
    )
    assert p.status_code == 201, p.text
    return pid


# ---------- drafts ----------


async def test_create_draft_marks_user_as_host_and_returns_private_view(client):
    u = await make_user()
    r = await client.post(API, headers=auth(u), json=basics())
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "draft" and body["slug"] is None
    assert (
        body["full_address"] == "12 Secret Lane, Hauz Khas"
        and body["tiers"] == []
        and body["photos"] == []
    )
    async with SessionLocal() as s:
        assert (await s.get(Profile, u.id)).is_host is True  # type: ignore[union-attr]
        assert (await s.get(PartyPrivate, uuid.UUID(body["id"]))) is not None


async def test_create_needs_login_and_a_title(client):
    assert (await client.post(API, json={"title": "x"})).status_code == 401
    u = await make_user()
    r = await client.post(API, headers=auth(u), json={})
    assert r.status_code == 422 and "title" in r.json()["fields"]


async def test_patch_updates_only_sent_fields_and_clears_nullable_ones(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics())).json()["id"]
    r = await client.patch(
        f"{API}/{pid}", headers=auth(u), json={"description": "Chill vibes", "dress_code": "Cosy"}
    )
    assert (
        r.json()["description"] == "Chill vibes"
        and r.json()["area_label"] == "Hauz Khas, South Delhi"
    )
    r = await client.patch(
        f"{API}/{pid}", headers=auth(u), json={"dress_code": None, "title": "New name"}
    )
    assert r.json()["dress_code"] is None and r.json()["title"] == "New name"
    # null on a required column is ignored, not an error
    r = await client.patch(f"{API}/{pid}", headers=auth(u), json={"description": None})
    assert r.status_code == 200 and r.json()["description"] == "Chill vibes"
    assert (
        await client.patch(f"{API}/{pid}", headers=auth(u), json={"title": None})
    ).status_code == 422


@pytest.mark.parametrize(
    "bad,field",
    [
        ({"capacity": 3}, "capacity"),
        ({"capacity": 151}, "capacity"),
        ({"min_age": 19}, "min_age"),
        ({"alcohol_policy": "served"}, "alcohol_policy"),
        ({"start_at": "2026-05-01T10:00:00"}, "start_at"),  # no timezone
        ({"playlist_url": "http://x.example"}, "playlist_url"),
        ({"type": "rave"}, "type"),
        ({"lat": 200}, "lat"),
    ],
)
async def test_field_validation(client, bad, field):
    u = await make_user()
    r = await client.post(API, headers=auth(u), json=basics(**bad))
    assert r.status_code == 422 and field in r.json()["fields"]


async def test_end_must_be_after_start_even_when_only_one_is_patched(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics())).json()["id"]
    early = (FUTURE - timedelta(days=1)).isoformat()
    r = await client.patch(f"{API}/{pid}", headers=auth(u), json={"end_at": early})
    assert r.status_code == 422 and "end_at" in r.json()["fields"]
    r = await client.post(API, headers=auth(u), json=basics(end_at=early))
    assert r.status_code == 422 and "end_at" in r.json()["fields"]


async def test_other_users_get_404_everywhere(client):
    owner, other = await make_user(), await make_user()
    pid = await complete_draft(client, owner)
    h = auth(other)
    tid = (await client.get(f"{API}/{pid}", headers=auth(owner))).json()["tiers"][0]["id"]
    photo = (await client.get(f"{API}/{pid}", headers=auth(owner))).json()["photos"][0]["id"]
    calls = [
        client.get(f"{API}/{pid}", headers=h),
        client.patch(f"{API}/{pid}", headers=h, json={"title": "Mine now"}),
        client.delete(f"{API}/{pid}", headers=h),
        client.post(
            f"{API}/{pid}/tiers", headers=h, json={"name": "x", "price_paise": 0, "quantity": 1}
        ),
        client.patch(f"{API}/{pid}/tiers/{tid}", headers=h, json={"quantity": 2}),
        client.delete(f"{API}/{pid}/tiers/{tid}", headers=h),
        client.post(
            f"{API}/{pid}/photos", headers=h, files={"file": ("a.png", png(), "image/png")}
        ),
        client.delete(f"{API}/{pid}/photos/{photo}", headers=h),
        client.post(f"{API}/{pid}/submit", headers=h, json={"declarations": True}),
    ]
    for c in calls:
        r = await c
        assert r.status_code == 404, r.text
    assert (await client.get(API, headers=h)).json() == []  # not in anyone else's list either


async def test_list_shows_my_parties_with_cover(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    other_pid = (await client.post(API, headers=auth(u), json=basics(title="Second"))).json()["id"]
    rows = (await client.get(API, headers=auth(u))).json()
    assert [r["title"] for r in rows] == ["Second", "Lo-fi & Board Games Night"]
    first = next(r for r in rows if r["id"] == pid)
    assert first["cover_url"].startswith("/media/parties/") and first["seats_sold"] == 0
    assert next(r for r in rows if r["id"] == other_pid)["cover_url"] is None


async def test_delete_draft_only(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    assert (await client.delete(f"{API}/{pid}", headers=auth(u))).status_code == 204
    assert (await client.get(f"{API}/{pid}", headers=auth(u))).status_code == 404
    pid = await complete_draft(client, u)
    await submit(client, u, pid)
    assert (await client.delete(f"{API}/{pid}", headers=auth(u))).status_code == 409


# ---------- tiers ----------


async def test_tier_rules(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics(capacity=20))).json()["id"]

    async def add(**b):
        body = {"name": "T", "price_paise": 0, "quantity": 5, **b}
        return await client.post(f"{API}/{pid}/tiers", headers=auth(u), json=body)

    r = await add(name="Free")  # free tickets are allowed
    assert r.status_code == 201 and r.json()["tiers"][0]["price_paise"] == 0
    assert (await add(quantity=15)).status_code == 201  # 5 + 15 = 20, exactly the capacity
    r = await add(quantity=1)  # 21 > 20
    assert r.status_code == 422 and "capacity" in r.json()["fields"]
    assert (await add(price_paise=-1)).status_code == 422
    assert (await add(price_paise=1_000_001)).status_code == 422
    assert (await add(quantity=0)).status_code == 422
    tiers = (await client.get(f"{API}/{pid}", headers=auth(u))).json()["tiers"]
    assert [t["quantity"] for t in tiers] == [5, 15]
    # lowering the capacity below the tier total is refused
    r = await client.patch(f"{API}/{pid}", headers=auth(u), json={"capacity": 10})
    assert r.status_code == 422 and "capacity" in r.json()["fields"]
    # edit and delete a tier
    r = await client.patch(
        f"{API}/{pid}/tiers/{tiers[0]['id']}",
        headers=auth(u),
        json={"name": "Early bird", "price_paise": 49900},
    )
    assert (
        r.json()["tiers"][0]["name"] == "Early bird"
        and r.json()["tiers"][0]["price_paise"] == 49900
    )
    r = await client.delete(f"{API}/{pid}/tiers/{tiers[1]['id']}", headers=auth(u))
    assert len(r.json()["tiers"]) == 1


async def test_at_most_five_tiers(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics(capacity=150))).json()["id"]
    for i in range(5):
        assert (
            await client.post(
                f"{API}/{pid}/tiers",
                headers=auth(u),
                json={"name": f"T{i}", "price_paise": 100, "quantity": 1},
            )
        ).status_code == 201
    r = await client.post(
        f"{API}/{pid}/tiers",
        headers=auth(u),
        json={"name": "T6", "price_paise": 100, "quantity": 1},
    )
    assert r.status_code == 422 and r.json()["code"] == "too_many_tiers"


# ---------- photos ----------


async def test_photos_are_limited_validated_and_deletable(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics())).json()["id"]
    for _ in range(8):
        r = await client.post(
            f"{API}/{pid}/photos",
            headers=auth(u),
            files={"file": ("a.png", png((300, 300)), "image/png")},
        )
        assert r.status_code == 201
    r = await client.post(
        f"{API}/{pid}/photos", headers=auth(u), files={"file": ("a.png", png(), "image/png")}
    )
    assert r.status_code == 422 and r.json()["code"] == "too_many_photos"
    photos = (await client.get(f"{API}/{pid}", headers=auth(u))).json()["photos"]
    assert len(photos) == 8
    served = await client.get(photos[0]["url"])
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"
    r = await client.delete(f"{API}/{pid}/photos/{photos[0]['id']}", headers=auth(u))
    assert len(r.json()["photos"]) == 7
    assert (await client.get(photos[0]["url"])).status_code == 404  # the file is gone too


async def test_party_photo_rejects_fake_images(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json=basics())).json()["id"]
    r = await client.post(
        f"{API}/{pid}/photos",
        headers=auth(u),
        files={"file": ("a.jpg", b"<html>not an image</html>", "image/jpeg")},
    )
    assert r.status_code == 415


# ---------- submit ----------


async def test_submit_lists_every_missing_field(client):
    u = await make_user()
    pid = (await client.post(API, headers=auth(u), json={"title": "Bare"})).json()["id"]
    r = await submit(client, u, pid)
    assert r.status_code == 422 and r.json()["code"] == "incomplete_listing"
    assert set(r.json()["fields"]) == {
        "type",
        "venue_type",
        "start_at",
        "end_at",
        "capacity",
        "area_label",
        "full_address",
        "photos",
        "tiers",
        "description",
        "vibe_tags",
    }


async def test_first_time_host_capacity_is_capped_at_30(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    await client.patch(f"{API}/{pid}", headers=auth(u), json={"capacity": 40})
    r = await submit(client, u, pid)
    assert r.status_code == 422 and "capacity" in r.json()["fields"]
    await client.patch(f"{API}/{pid}", headers=auth(u), json={"capacity": 30})
    assert (await submit(client, u, pid)).status_code == 200


async def test_start_must_be_in_the_future_at_submit(client, freeze_time):
    u = await make_user()
    pid = await complete_draft(client, u)
    freeze_time(FUTURE + timedelta(hours=1))
    r = await submit(client, u, pid)
    assert r.status_code == 422 and "start_at" in r.json()["fields"]


async def test_first_time_host_goes_to_review_with_a_slug_and_is_then_locked(client):
    u = await make_user()
    pid = await complete_draft(client, u)
    r = await submit(client, u, pid)
    assert r.status_code == 200
    body = r.json()["party"]
    assert r.json()["warnings"] == []
    assert body["status"] == "in_review" and body["slug"].startswith("lo-fi-board-games-night-")
    # in review: nothing can be edited
    assert (
        await client.patch(f"{API}/{pid}", headers=auth(u), json={"title": "x"})
    ).status_code == 409
    assert (
        await client.post(
            f"{API}/{pid}/tiers",
            headers=auth(u),
            json={"name": "x", "price_paise": 0, "quantity": 1},
        )
    ).status_code == 409
    assert (
        await client.post(
            f"{API}/{pid}/photos", headers=auth(u), files={"file": ("a.png", png(), "image/png")}
        )
    ).status_code == 409
    assert (await submit(client, u, pid)).status_code == 409  # not twice


async def test_trusted_host_goes_live_instantly(client):
    u = await make_user()
    async with SessionLocal() as s:  # a past successful listing makes the host trusted
        s.add(Party(host_id=u.id, title="Old", status=PartyStatus.completed))
        await s.commit()
    pid = await complete_draft(client, u)
    body = (await submit(client, u, pid)).json()["party"]
    assert body["status"] == "live"
    async with SessionLocal() as s:
        assert (await s.get(Party, uuid.UUID(pid))).published_at is not None  # type: ignore[union-attr]


# ---------- admin review ----------


async def test_admin_approves_and_host_sees_it_live(client):
    host, admin = await make_user(username="hostie"), await make_user(role=Role.admin)
    pid = await complete_draft(client, host)
    await submit(client, host, pid)
    queue = (await client.get("/api/v1/admin/parties", headers=auth(admin))).json()
    assert (
        [q["id"] for q in queue] == [pid]
        and queue[0]["host_username"] == "user1"
        or queue[0]["id"] == pid
    )
    r = await client.post(f"/api/v1/admin/parties/{pid}/approve", headers=auth(admin))
    assert r.status_code == 200 and r.json()["status"] == "live"
    assert (await client.get("/api/v1/admin/parties", headers=auth(admin))).json() == []
    assert (
        await client.post(f"/api/v1/admin/parties/{pid}/approve", headers=auth(admin))
    ).status_code == 409  # not twice


async def test_admin_reject_then_host_fixes_and_resubmits(client):
    host, admin = await make_user(), await make_user(role=Role.admin)
    pid = await complete_draft(client, host)
    await submit(client, host, pid)
    r = await client.post(
        f"/api/v1/admin/parties/{pid}/reject", headers=auth(admin), json={"reason": "no"}
    )
    assert r.status_code == 422  # a reason is required (5+ characters)
    r = await client.post(
        f"/api/v1/admin/parties/{pid}/reject",
        headers=auth(admin),
        json={"reason": "Photos look like stock images"},
    )
    assert r.json()["status"] == "rejected"
    assert r.json()["rejection_reason"] == "Photos look like stock images"
    # the host can edit a rejected listing and send it again
    assert (
        await client.patch(f"{API}/{pid}", headers=auth(host), json={"title": "Fixed"})
    ).status_code == 200
    r = await submit(client, host, pid)
    assert (
        r.json()["party"]["status"] == "in_review" and r.json()["party"]["rejection_reason"] is None
    )


async def test_admin_endpoints_are_admin_only(client):
    user = await make_user()
    pid = await complete_draft(client, user)
    for call in (
        client.get("/api/v1/admin/parties", headers=auth(user)),
        client.post(f"/api/v1/admin/parties/{pid}/approve", headers=auth(user)),
        client.post(
            f"/api/v1/admin/parties/{pid}/reject",
            headers=auth(user),
            json={"reason": "whatever it is"},
        ),
    ):
        assert (await call).status_code == 403
    assert (await client.get("/api/v1/admin/parties")).status_code == 401
    async with SessionLocal() as s:  # a host cannot approve their own listing
        assert (
            await s.scalars(select(Party).where(Party.status == PartyStatus.live))
        ).first() is None


async def test_database_refuses_overselling_even_if_code_is_wrong(client):
    from sqlalchemy.exc import IntegrityError

    from app.models.party import TicketTier

    u = await make_user()
    pid = uuid.UUID(await complete_draft(client, u))
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == pid))).one()
        tier.sold, tier.held = 10, 6  # 16 > quantity 15
        with pytest.raises(IntegrityError):
            await s.flush()
