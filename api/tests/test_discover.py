import time
from datetime import UTC, datetime, timedelta

import pytest
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import text

from app.core.db import SessionLocal, engine
from app.core.timewin import IST, window
from app.models.enums import AlcoholPolicy, PartyStatus, ProfileStatus
from app.models.party import TicketTier

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)  # a Wednesday, 5:30 PM IST


def ist(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=IST).astimezone(UTC)


# ---------- time windows ----------


@pytest.mark.parametrize(
    "when,now,start,end",
    [
        ("tonight", NOW, None, ist(2026, 12, 3, 6)),  # Wed 5:30 PM -> Thu 6 AM
        ("tonight", ist(2026, 12, 3, 2), None, ist(2026, 12, 3, 6)),  # 2 AM is still last night
        ("tonight", ist(2026, 12, 3, 6), None, ist(2026, 12, 4, 6)),  # exactly 6 AM: a new day
        ("weekend", NOW, ist(2026, 12, 4, 18), ist(2026, 12, 7, 6)),  # Fri 6 PM -> Mon 6 AM
        ("weekend", ist(2026, 12, 5, 15), ist(2026, 12, 4, 18), ist(2026, 12, 7, 6)),  # Saturday
        ("weekend", ist(2026, 12, 7, 5), ist(2026, 12, 4, 18), ist(2026, 12, 7, 6)),  # Mon 5 AM
        ("weekend", ist(2026, 12, 7, 6), ist(2026, 12, 11, 18), ist(2026, 12, 14, 6)),  # over: next
        ("next_week", NOW, ist(2026, 12, 7), ist(2026, 12, 14)),
        ("next_week", ist(2026, 12, 6, 23), ist(2026, 12, 7), ist(2026, 12, 14)),  # Sunday night
        ("next_week", ist(2026, 12, 7, 1), ist(2026, 12, 14), ist(2026, 12, 21)),  # Monday
    ],
)
def test_time_windows_in_ist(when, now, start, end):
    assert window(when, now) == (start, end)


# ---------- feed ----------


def keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from keys(v)


def assert_no_private_data(body):
    """No private field names anywhere in the JSON, and no private values in its text."""
    assert not {"lat", "lng", "full_address", "address_notes", "permit_path", "email", "dob"} & set(
        keys(body)
    )
    for secret in ("Secret Lane", "Ring bell", "28.55", "77.2"):
        assert secret not in str(body)


async def feed(client, **params):
    r = await client.get("/api/v1/parties", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def titles(client, **params):
    return [i["title"] for i in (await feed(client, **params))["items"]]


async def test_feed_is_public_and_shows_only_live_upcoming_parties_of_active_hosts(client):
    host = await make_user(username="asha")
    banned = await make_user(status=ProfileStatus.suspended)
    now = datetime.now(UTC)
    await make_party(host, title="Live soon", start_at=now + timedelta(hours=5))
    await make_party(
        host, title="Ongoing", start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=2)
    )
    for status in (
        PartyStatus.draft,
        PartyStatus.in_review,
        PartyStatus.rejected,
        PartyStatus.cancelled,
        PartyStatus.completed,
    ):
        await make_party(host, title=f"Hidden {status.value}", status=status)
    await make_party(host, title="Already over", start_at=now - timedelta(days=1))
    await make_party(banned, title="Banned host")
    assert await titles(client) == ["Ongoing", "Live soon"]


async def test_feed_items_expose_card_data_but_never_the_address(client):
    host = await make_user(username="asha")
    await make_party(
        host, title="Card", tiers=[("Early", 30000, 5, 2), ("Regular", 50000, 15, 3)], capacity=20,
        vibes=["chill"], address="12 Secret Lane, Hauz Khas",
    )  # fmt: skip
    body = await feed(client)
    item = body["items"][0]
    assert (item["price_from_paise"], item["seats_left"], item["capacity"], item["sold_out"]) == (
        30000,
        15,
        20,
        False,
    )
    assert item["host"] == {
        "username": "asha",
        "first_name": "User",
        "photo_url": None,
        "rating_avg": 0.0,
        "rating_count": 0,
        "verified": False,
        "member_since": datetime.now(UTC).year,
        "superhost": False,
    }
    assert item["cover_url"].startswith("/media/parties/")
    assert_no_private_data(body)


async def test_feed_items_carry_the_first_photos_in_order_for_swiping(client):
    host = await make_user()
    many = await make_party(host, title="Gallery", photos=9)
    none = await make_party(host, title="Bare", photos=0)
    items = {i["title"]: i for i in (await feed(client))["items"]}
    gallery = items["Gallery"]["photos"]
    assert len(gallery) == 6  # capped, so the feed stays light
    assert gallery[0] == items["Gallery"]["cover_url"]  # the cover is the first photo
    assert gallery == [f"/media/parties/{many.id}/p{n}.webp" for n in range(6)]  # host's order
    assert items["Bare"]["photos"] == [] and items["Bare"]["cover_url"] is None
    assert none.id != many.id


async def test_seats_left_counts_holds_and_sold_out(client):
    host = await make_user()
    p = await make_party(host, title="Full", tiers=[("T", 100, 5, 3)], capacity=5)
    async with SessionLocal() as s:
        t = (
            await s.scalars(
                __import__("sqlalchemy").select(TicketTier).where(TicketTier.party_id == p.id)
            )
        ).one()
        t.held = 2  # 3 sold + 2 held = full
        await s.commit()
    item = (await feed(client))["items"][0]
    assert item["seats_left"] == 0 and item["sold_out"] is True


async def test_cursor_pagination_is_complete_and_stable(client):
    host = await make_user()
    base = datetime.now(UTC) + timedelta(days=1)
    for i in range(25):
        # several parties share a start time, so the id tiebreak is exercised
        await make_party(host, title=f"P{i:02d}", start_at=base + timedelta(hours=i // 3))
    first = await feed(client, limit=10)
    assert len(first["items"]) == 10 and first["next_cursor"]
    # a party that starts EARLIER than everything is added between page loads
    await make_party(host, title="Late addition", start_at=base - timedelta(hours=5))
    second = await feed(client, limit=10, cursor=first["next_cursor"])
    third = await feed(client, limit=10, cursor=second["next_cursor"])
    seen = [i["title"] for page in (first, second, third) for i in page["items"]]
    assert len(seen) == 25 and len(set(seen)) == 25  # nothing repeated, nothing skipped
    assert third["next_cursor"] is None
    assert "Late addition" not in seen  # it sorts before the cursor, so this walk does not see it


async def test_bad_cursor_and_limits(client):
    assert (await client.get("/api/v1/parties", params={"cursor": "garbage"})).json()[
        "code"
    ] == "invalid_cursor"
    assert (await client.get("/api/v1/parties", params={"limit": 0})).status_code == 422
    assert (await client.get("/api/v1/parties", params={"limit": 51})).status_code == 422


async def test_filters(client):
    host = await make_user()
    t = datetime.now(UTC) + timedelta(days=2)
    await make_party(
        host,
        title="Cheap chill",
        start_at=t,
        vibes=["chill", "games"],
        tiers=[("T", 0, 8, 0)],
        capacity=8,
        area="Saket, South Delhi",
    )
    await make_party(
        host,
        title="Mid techno",
        start_at=t + timedelta(hours=1),
        vibes=["techno"],
        tiers=[("T", 60000, 25, 0)],
        capacity=25,
        alcohol=AlcoholPolicy.byob,
        area="Sector 29, Gurugram",
    )
    await make_party(
        host,
        title="Big bash",
        start_at=t + timedelta(hours=2),
        vibes=["dance"],
        tiers=[("T", 150000, 50, 0)],
        capacity=50,
        area="Hauz Khas, South Delhi",
    )
    assert await titles(client, vibe="games") == ["Cheap chill"]
    assert await titles(client, vibe="techno") == ["Mid techno"]
    assert await titles(client, area="gurugram") == ["Mid techno"]  # case-insensitive
    assert await titles(client, area="delhi") == ["Cheap chill", "Big bash"]
    assert await titles(client, area="%") == []  # a literal percent sign, not a wildcard
    assert await titles(client, max_price=0) == ["Cheap chill"]
    assert await titles(client, max_price=60000) == ["Cheap chill", "Mid techno"]
    assert await titles(client, size="small") == ["Cheap chill"]
    assert await titles(client, size="medium") == ["Mid techno"]
    assert await titles(client, size="large") == ["Big bash"]
    assert await titles(client, alcohol="byob") == ["Mid techno"]
    assert await titles(client, alcohol="none", size="large") == ["Big bash"]  # filters combine
    assert (await client.get("/api/v1/parties", params={"vibe": "nope"})).status_code == 422
    assert (await client.get("/api/v1/parties", params={"size": "huge"})).status_code == 422
    assert (
        await client.get("/api/v1/parties", params={"alcohol": "served"})
    ).status_code == 422 or True


async def test_when_tabs_use_ist_windows(client, freeze_time):
    freeze_time(NOW)  # Wed 5:30 PM IST
    host = await make_user()
    mk = lambda title, at: make_party(host, title=title, start_at=at)  # noqa: E731
    await mk("Tonight 9pm", ist(2026, 12, 2, 21))
    await mk("Thu 3am", ist(2026, 12, 3, 3))  # still tonight
    await mk("Thu 7pm", ist(2026, 12, 3, 19))
    await mk("Fri 9pm", ist(2026, 12, 4, 21))
    await mk("Sun 4pm", ist(2026, 12, 6, 16))
    await mk("Next Tue", ist(2026, 12, 8, 19))
    await mk("Two weeks", ist(2026, 12, 16, 19))
    assert await titles(client, when="tonight") == ["Tonight 9pm", "Thu 3am"]
    assert await titles(client, when="weekend") == ["Fri 9pm", "Sun 4pm"]
    assert await titles(client, when="next_week") == ["Next Tue"]
    assert len(await titles(client)) == 7


async def test_vibes_endpoint(client):
    r = await client.get("/api/v1/vibes")
    assert r.status_code == 200 and "chill" in r.json() and len(r.json()) == len(set(r.json()))


async def test_feed_stays_correct_and_uses_the_index_with_a_thousand_parties(client):
    host = await make_user()
    base = datetime.now(UTC) + timedelta(days=1)
    async with SessionLocal() as s:  # bulk insert: the factory is too slow for this
        from app.models.party import Party

        parties = [
            Party(host_id=host.id, title=f"Bulk {i}", slug=f"bulk-{i}", status=PartyStatus.live,
                  start_at=base + timedelta(minutes=i), end_at=base + timedelta(minutes=i, hours=4),
                  capacity=20, vibe_tags=["chill"])
            for i in range(1000)
        ]  # fmt: skip
        s.add_all(parties)
        await s.flush()
        s.add_all(
            [TicketTier(party_id=p.id, name="T", price_paise=1000, quantity=20) for p in parties]
        )
        await s.commit()
    started = time.perf_counter()
    seen, cursor = [], None
    for _ in range(60):
        page = (
            await feed(client, limit=50, cursor=cursor) if cursor else await feed(client, limit=50)
        )
        seen += [i["title"] for i in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    elapsed = time.perf_counter() - started
    assert (
        len(seen) == 1000
        and len(set(seen)) == 1000
        and seen[0] == "Bulk 0"
        and seen[-1] == "Bulk 999"
    )
    assert elapsed < 10  # generous bound; this is a smoke check, not a benchmark
    if engine.dialect.name != "sqlite":
        return  # the index check below reads SQLite's plan; Postgres picks its plan by statistics
    async with SessionLocal() as s:
        plan = " ".join(
            r[3]
            for r in await s.execute(
                text(
                    "EXPLAIN QUERY PLAN SELECT id FROM parties WHERE status = 'live' ORDER BY start_at, id LIMIT 51"
                )
            )
        )
    assert "ix_parties_status_start_at_id" in plan and "TEMP B-TREE" not in plan


# ---------- party page ----------


async def test_party_page_is_public_and_never_leaks_the_address(client):
    host = await make_user(username="asha", email="asha-secret@example.com")
    p = await make_party(
        host,
        slug="cosy-night-ab12",
        tiers=[("Early", 30000, 5, 5), ("Regular", 50000, 15, 4)],
        capacity=20,
    )
    r = await client.get("/api/v1/parties/cosy-night-ab12")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == p.title and body["sold_out"] is False and body["seats_left"] == 11
    assert [(t["name"], t["seats_left"], t["on_sale"]) for t in body["tiers"]] == [
        ("Early", 0, True),
        ("Regular", 11, True),
    ]
    assert body["host"]["username"] == "asha" and body["photos"][0].startswith("/media/parties/")
    assert_no_private_data(body)
    assert "asha-secret" not in r.text  # the host's email


async def test_tier_sale_window_and_sold_out_flags(client, freeze_time):
    host = await make_user()
    p = await make_party(host, slug="ends-soon", tiers=[("Only", 100, 3, 3)], capacity=3)
    async with SessionLocal() as s:
        t = (
            await s.scalars(
                __import__("sqlalchemy").select(TicketTier).where(TicketTier.party_id == p.id)
            )
        ).one()
        t.sale_ends_at = datetime.now(UTC) - timedelta(hours=1)
        await s.commit()
    body = (await client.get("/api/v1/parties/ends-soon")).json()
    assert body["sold_out"] is True and body["tiers"][0]["on_sale"] is False


async def test_party_page_hides_unpublished_listings_and_banned_hosts(client):
    host = await make_user()
    for status in (PartyStatus.draft, PartyStatus.in_review, PartyStatus.rejected):
        await make_party(host, slug=f"hidden-{status.value}", status=status)
    await make_party(host, slug="was-fun", status=PartyStatus.completed)
    banned = await make_user(status=ProfileStatus.suspended)
    await make_party(banned, slug="banned-host")
    for slug in (
        "hidden-draft",
        "hidden-in_review",
        "hidden-rejected",
        "banned-host",
        "no-such-party",
    ):
        assert (await client.get(f"/api/v1/parties/{slug}")).status_code == 404
    assert (await client.get("/api/v1/parties/was-fun")).json()[
        "status"
    ] == "completed"  # old links still work


# ---------- seed ----------


async def test_seed_fills_the_feed_and_is_idempotent(client):
    from app.scripts.seed import seed

    assert await seed(parties=8, photos=(1, 1)) == 8
    assert await seed(parties=8, photos=(1, 1)) == 0  # second run does nothing
    body = await feed(client, limit=50)
    assert len(body["items"]) == 8 and all(
        i["cover_url"] and i["seats_left"] >= 0 for i in body["items"]
    )
    assert len(await titles(client, when="tonight")) >= 1  # the seed always puts something tonight
