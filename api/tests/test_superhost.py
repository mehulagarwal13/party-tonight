"""Superhost: hosts who meet every target get the badge, a place in Superhost picks and a lower
commission; a host who slips loses it. Both are told."""

from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.enums import BookingStatus, NotificationKind, PartyStatus
from app.models.notification import Notification
from app.models.profile import Profile
from app.services import settings as svc
from app.services import superhost
from app.services.pricing import fees_for_host

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)
    svc.clear_cache()
    yield
    svc.clear_cache()


async def great_host(parties=5, *, full=True, rating=4.9, reviews=8, verified=True, username=None):
    """A host with `parties` finished parties, each with 3 paying guests at the door. The first
    one sold out when `full`."""
    host = await make_user(verified=verified, is_host=True, username=username)
    for i in range(parties):
        past = NOW - timedelta(days=30 + i)
        sold = 20 if full and i == 0 else 5
        party = await make_party(
            host, status=PartyStatus.completed, start_at=past, end_at=past + timedelta(hours=4),
            tiers=[("Regular", 50000, 20, sold)],
        )  # fmt: skip
        for _ in range(3):
            await make_booking(
                party, await make_user(), status=BookingStatus.completed, checked_in_at=past
            )
    async with SessionLocal() as s:
        p = await s.get(Profile, host.id)
        assert p is not None
        p.rating_avg, p.rating_count = rating, reviews
        await s.commit()
    return host


async def check():
    async with SessionLocal() as s:
        out = await superhost.check_all(s, NOW)
        await s.commit()
        return out


async def kinds(user):
    async with SessionLocal() as s:
        rows = await s.scalars(select(Notification.kind).where(Notification.user_id == user.id))
        return list(rows)


async def goals(client, user):
    r = await client.get("/api/v1/host/superhost", headers=auth(user))
    assert r.status_code == 200
    return r.json()


async def test_a_host_who_meets_every_target_becomes_a_superhost_once(client):
    host = await great_host()
    body = await goals(client, host)
    assert body["superhost"] is False and all(g["done"] for g in body["goals"])
    assert (body["commission_bps"], body["superhost_commission_bps"]) == (500, 300)
    assert await check() == {"earned": 1, "lost": 0}
    assert await check() == {"earned": 0, "lost": 0}  # safe to run again
    assert await kinds(host) == [NotificationKind.superhost_earned]
    body = await goals(client, host)
    assert body["superhost"] is True and body["since"].startswith("2026-12-07")


@pytest.mark.parametrize(
    ("kw", "missing"),
    [
        ({"parties": 4}, "parties"),
        ({"rating": 4.5}, "rating"),
        ({"reviews": 3}, "rating"),
        ({"full": False}, "full_house"),
        ({"verified": False}, "verified"),
    ],
)
async def test_each_target_is_needed(client, kw, missing):
    host = await great_host(**kw)
    body = await goals(client, host)
    assert [g["key"] for g in body["goals"] if not g["done"]] == [missing]
    assert await check() == {"earned": 0, "lost": 0}


async def test_the_rating_goal_counts_reviews_then_shows_the_average(client):
    low = await great_host(rating=4.5)
    few = await great_host(reviews=3)
    rating = [
        next(g for g in (await goals(client, u))["goals"] if g["key"] == "rating")
        for u in (low, few)
    ]
    assert [(g["progress"], g["target"], g["text"]) for g in rating] == [
        (0, 1, "you are at 4.5"), (3, 5, "from at least 5 reviews"),
    ]  # fmt: skip


async def test_cancelling_too_often_loses_the_status_and_the_host_is_told(client):
    host = await great_host()
    await check()
    for _ in range(2):
        party = await make_party(host, status=PartyStatus.cancelled)
        async with SessionLocal() as s:
            (await s.get(type(party), party.id)).cancelled_at = NOW - timedelta(days=1)  # type: ignore[union-attr]
            await s.commit()
    reliable = next(g for g in (await goals(client, host))["goals"] if g["key"] == "reliable")
    assert (reliable["progress"], reliable["target"], reliable["done"]) == (2, 1, False)
    assert await check() == {"earned": 0, "lost": 1}
    assert await kinds(host) == [NotificationKind.superhost_earned, NotificationKind.superhost_lost]


async def test_old_parties_stop_counting_after_a_year(client, freeze_time):
    host = await great_host()
    freeze_time(NOW + timedelta(days=400))
    async with SessionLocal() as s:
        assert (await superhost.check_all(s, NOW + timedelta(days=400))) == {"earned": 0, "lost": 0}
    parties = next(g for g in (await goals(client, host))["goals"] if g["key"] == "parties")
    assert parties["progress"] == 0


async def test_a_superhost_pays_the_lower_commission_and_guests_pay_the_same():
    host = await great_host()
    async with SessionLocal() as s:
        assert (await fees_for_host(s, host.id)).host_commission_bps == 500
    await check()
    async with SessionLocal() as s:
        r = await fees_for_host(s, host.id)
        assert (r.guest_fee_bps, r.host_commission_bps) == (500, 300)  # guests pay the same


async def test_superhosts_carry_the_badge_and_have_their_own_feed(client):
    star = await great_host(username="star")
    other = await make_user(is_host=True, username="other")
    await check()
    await make_party(star, title="Star party")
    await make_party(other, title="Other party")
    items = (await client.get("/api/v1/parties")).json()["items"]
    assert {i["title"]: i["host"]["superhost"] for i in items} == {
        "Star party": True, "Other party": False,
    }  # fmt: skip
    picks = (await client.get("/api/v1/parties", params={"superhost": "true"})).json()["items"]
    assert [i["title"] for i in picks] == ["Star party"]
    assert (await client.get("/api/v1/u/star")).json()["superhost"] is True
    assert (await client.get("/api/v1/u/other")).json()["superhost"] is False


async def test_progress_needs_a_login(client):
    assert (await client.get("/api/v1/host/superhost")).status_code == 401
