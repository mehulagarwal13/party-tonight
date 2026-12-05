from datetime import UTC, datetime, timedelta

import pytest
from factories.parties import make_party
from factories.users import make_user

from app.models.enums import AlcoholPolicy
from app.models.party import TicketTier

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)  # a Wednesday


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def titles(client, **params):
    r = await client.get("/api/v1/parties", params=params)
    assert r.status_code == 200, r.text
    return sorted(i["title"] for i in r.json()["items"])


async def seed():
    host = await make_user()
    soon = NOW + timedelta(days=1)
    await make_party(
        host,
        title="Free chill",
        vibes=["chill"],
        tiers=[("Free", 0, 10, 0)],
        capacity=10,
        start_at=soon,
    )
    await make_party(
        host,
        title="Cheap techno",
        vibes=["techno"],
        tiers=[("R", 30000, 10, 0)],
        capacity=20,
        alcohol=AlcoholPolicy.byob,
        start_at=soon,
    )
    await make_party(
        host,
        title="Mid dance",
        vibes=["dance", "chill"],
        tiers=[("R", 80000, 10, 0)],
        capacity=40,
        start_at=soon,
    )
    await make_party(
        host,
        title="Pricey dinner",
        vibes=["dinner"],
        tiers=[("R", 200000, 10, 0)],
        capacity=12,
        start_at=soon,
    )


async def test_several_vibes_mean_any_of_them(client):
    await seed()
    assert await titles(client, vibe=["chill"]) == ["Free chill", "Mid dance"]
    assert await titles(client, vibe=["techno", "dinner"]) == ["Cheap techno", "Pricey dinner"]
    assert await titles(client, vibe=["chill", "techno", "dinner"]) == [
        "Cheap techno",
        "Free chill",
        "Mid dance",
        "Pricey dinner",
    ]


async def test_several_price_bands_combine_and_the_old_single_value_still_works(client):
    await seed()
    assert await titles(client, price=["free"]) == ["Free chill"]
    assert await titles(client, price=["free", "over_1000"]) == ["Free chill", "Pricey dinner"]
    assert await titles(client, price=["to_500", "500_to_1000"]) == ["Cheap techno", "Mid dance"]
    assert await titles(client, max_price=50000) == ["Cheap techno", "Free chill"]  # the old way


async def test_several_sizes_and_drinks_and_days(client):
    await seed()
    assert await titles(client, size=["small", "large"]) == [
        "Free chill",
        "Mid dance",
        "Pricey dinner",
    ]
    assert await titles(client, alcohol=["byob", "none"]) == [
        "Cheap techno",
        "Free chill",
        "Mid dance",
        "Pricey dinner",
    ]
    assert await titles(client, alcohol=["byob"]) == ["Cheap techno"]


async def test_different_filters_all_have_to_hold(client):
    await seed()
    assert await titles(client, vibe=["chill", "techno"], price=["free", "to_500"]) == [
        "Cheap techno",
        "Free chill",
    ]
    assert await titles(client, vibe=["chill", "techno"], price=["to_500"]) == ["Cheap techno"]
    assert await titles(client, vibe=["chill"], size=["small"], price=["free"]) == ["Free chill"]


async def test_bad_choices_are_refused(client):
    await seed()
    assert (
        await client.get("/api/v1/parties", params={"vibe": ["chill", "nonsense"]})
    ).status_code == 422
    assert (await client.get("/api/v1/parties", params={"price": ["cheap"]})).status_code == 422
    assert (await client.get("/api/v1/parties", params={"size": ["huge"]})).status_code == 422


async def test_several_time_windows_combine(client):
    from app.core.timewin import IST

    host = await make_user()

    def ist(d, h):
        return datetime(2026, 12, d, h, tzinfo=IST).astimezone(UTC)

    await make_party(host, title="Tonight", start_at=ist(2, 20))  # Wed night
    await make_party(host, title="Saturday", start_at=ist(5, 20))  # this weekend
    await make_party(host, title="Next Tuesday", start_at=ist(8, 20))  # next week
    assert await titles(client, when=["tonight"]) == ["Tonight"]
    assert await titles(client, when=["tonight", "weekend"]) == ["Saturday", "Tonight"]
    assert await titles(client, when=["weekend", "next_week"]) == ["Next Tuesday", "Saturday"]
    assert await titles(client, when=["tonight", "weekend", "next_week"]) == [
        "Next Tuesday",
        "Saturday",
        "Tonight",
    ]


async def test_a_party_with_no_ticket_types_is_not_shown_and_prices_and_seats_stay_right(client):
    from sqlalchemy import delete

    from app.core.db import SessionLocal

    host = await make_user()
    soon = NOW + timedelta(days=1)
    bare = await make_party(host, title="No tickets", start_at=soon)
    await make_party(
        host,
        title="Two tiers",
        tiers=[("A", 30000, 5, 2), ("B", 80000, 10, 3)],
        capacity=15,
        start_at=soon,
    )
    async with SessionLocal() as s:
        await s.execute(delete(TicketTier).where(TicketTier.party_id == bare.id))
        await s.commit()
    r = await client.get("/api/v1/parties")
    items = r.json()["items"]
    assert [i["title"] for i in items] == ["Two tiers"]
    assert (items[0]["price_from_paise"], items[0]["seats_left"]) == (30000, 10)  # 3 + 7 seats left
