from datetime import UTC, datetime, timedelta

from factories.parties import make_party
from factories.users import make_user

from app.models.enums import PartyStatus

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


async def test_a_shared_link_gets_a_title_picture_and_when_where_and_price(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(
        await make_user(), title="Rooftop Sunset", start_at=NOW + timedelta(days=3),
        area="Hauz Khas, South Delhi", tiers=[("Regular", 69900, 10, 0)],
    )  # fmt: skip
    r = await client.get(f"/api/v1/og/p/{party.slug}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert '<meta property="og:title" content="Rooftop Sunset">' in page
    assert "Hauz Khas, South Delhi" in page and "from ₹699" in page and "twitter:card" in page
    assert f"/p/{party.slug}" in page and 'property="og:image"' in page
    assert r.headers["cache-control"] == "public, max-age=300"


async def test_nothing_private_or_unsafe_ends_up_in_the_preview(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(
        await make_user(), title='<script>alert("x")</script> Party', start_at=NOW + timedelta(days=3),
        address="12 Secret Lane, Hauz Khas",
    )  # fmt: skip
    page = (await client.get(f"/api/v1/og/p/{party.slug}")).text
    assert "<script>" not in page and "&lt;script&gt;" in page  # escaped, not run
    for secret in ("Secret Lane", "full_address", "@example.com", "phone"):
        assert secret not in page


async def test_a_draft_or_unknown_party_has_no_preview(client, freeze_time):
    freeze_time(NOW)
    draft = await make_party(await make_user(), status=PartyStatus.draft, slug="a-draft-party")
    assert (await client.get(f"/api/v1/og/p/{draft.slug}")).status_code == 404
    assert (await client.get("/api/v1/og/p/no-such-party")).status_code == 404


async def test_the_structured_data_is_valid_json_without_markup_and_has_no_address(
    client, freeze_time
):
    import json
    import re

    freeze_time(NOW)
    party = await make_party(
        await make_user(), title='Tom & "Jerry" </script><b>', start_at=NOW + timedelta(days=3),
        address="12 Secret Lane, Hauz Khas", tiers=[("Regular", 50000, 10, 0)],
    )  # fmt: skip
    page = (await client.get(f"/api/v1/og/p/{party.slug}")).text
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    assert block, "the structured data is there and its script tag was not closed early"
    data = json.loads(block.group(1))
    assert data["@type"] == "Event" and data["name"] == 'Tom & "Jerry" </script><b>'
    assert data["offers"]["price"] == "500.00" and data["offers"]["priceCurrency"] == "INR"
    assert data["location"]["name"] == "Hauz Khas, South Delhi"
    assert "Secret Lane" not in page and "28.55" not in page
    assert "<b>" not in block.group(1)
