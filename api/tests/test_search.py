from datetime import UTC, datetime, timedelta

from factories.parties import make_party
from factories.users import make_user

from app.core.timewin import IST


async def titles(client, **params):
    r = await client.get("/api/v1/parties", params=params)
    assert r.status_code == 200, r.text
    return [i["title"] for i in r.json()["items"]], r.json()["items"]


async def test_free_text_finds_words_in_title_description_area_vibe_and_host(client):
    asha = await make_user(username="asha", full_name="Asha Rao")
    await make_party(asha, title="Terrace Jazz", area="Saket", description="live saxophone")
    await make_party(asha, title="Board games", area="Hauz Khas", vibes=["chill"])
    await make_party(
        await make_user(username="ravi", full_name="Ravi Menon"),
        title="Quiet reading",
        area="Dwarka",
    )
    assert (await titles(client, q="jazz"))[0] == ["Terrace Jazz"]
    assert (await titles(client, q="SAXOPHONE"))[0] == ["Terrace Jazz"]  # description, any case
    assert (await titles(client, q="saket"))[0] == ["Terrace Jazz"]  # area
    assert (await titles(client, q="chill"))[0] == ["Board games"]  # vibe
    assert (await titles(client, q="ravi"))[0] == ["Quiet reading"]  # host name
    assert sorted((await titles(client, q="asha"))[0]) == ["Board games", "Terrace Jazz"]


async def test_every_word_must_match_and_wildcards_are_literal(client):
    host = await make_user()
    await make_party(host, title="Salsa night", area="Saket")
    await make_party(host, title="Salsa brunch", area="Dwarka")
    assert (await titles(client, q="salsa saket"))[0] == ["Salsa night"]
    assert (await titles(client, q="salsa goa"))[0] == []
    assert (await titles(client, q="%"))[0] == []  # not "match everything"


async def test_a_day_filter_uses_the_indian_calendar_day(client):
    host = await make_user()
    day = datetime(2026, 12, 20, tzinfo=IST)
    await make_party(host, title="Late night", start_at=(day + timedelta(hours=23)).astimezone(UTC))
    await make_party(host, title="Next day", start_at=(day + timedelta(hours=25)).astimezone(UTC))
    assert (await titles(client, on="2026-12-20"))[0] == ["Late night"]
    assert (await titles(client, on="2026-12-21"))[0] == ["Next day"]


async def test_near_me_keeps_parties_inside_the_radius_and_gives_only_whole_km(client):
    host = await make_user()
    await make_party(host, title="Close", lat=28.56, lng=77.21)  # about 1.5 km from the point
    await make_party(host, title="Far", lat=28.70, lng=77.10)  # about 20 km
    await make_party(host, title="Nowhere", lat=0.0, lng=0.0)
    names, items = await titles(client, lat=28.55, lng=77.2, radius_km=5)
    assert names == ["Close"]
    assert isinstance(items[0]["distance_km"], int) and 1 <= items[0]["distance_km"] <= 3
    names, _ = await titles(client, lat=28.55, lng=77.2, radius_km=50)
    assert sorted(names) == ["Close", "Far"]
    plain = (await titles(client))[1]
    assert all(i["distance_km"] is None for i in plain)  # no search point, no distance


async def test_near_me_needs_both_coordinates(client):
    r = await client.get("/api/v1/parties", params={"lat": 28.5})
    assert r.status_code == 422
    r = await client.get("/api/v1/parties", params={"on": "nope"})
    assert r.status_code == 422
