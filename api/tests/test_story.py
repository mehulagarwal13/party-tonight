import io
from datetime import UTC, datetime, timedelta

import pytest
from factories.parties import make_party
from factories.users import make_user
from PIL import Image
from sqlalchemy import update

from app.adapters.storage import get_storage
from app.core.db import SessionLocal
from app.models.enums import PartyStatus
from app.models.party import TicketTier
from app.services.story import StoryText, seats_text, story_text, when_text


@pytest.mark.parametrize(
    "left,text",
    [
        (0, "Sold out"),
        (-3, "Sold out"),
        (1, "Only 1 seat left"),
        (5, "Only 5 seats left"),
        (6, "6 seats left"),
        (40, "40 seats left"),
    ],
)
def test_seats_text(left, text):
    assert seats_text(left) == text


def test_when_is_shown_in_india_time():
    assert when_text(datetime(2026, 12, 20, 14, 30, tzinfo=UTC)) == "Sun 20 Dec · 8:00 PM"
    assert when_text(datetime(2026, 12, 20, 18, 30, tzinfo=UTC)) == "Mon 21 Dec · 12:00 AM"
    assert when_text(datetime(2026, 12, 21, 3, 35, tzinfo=UTC)) == "Mon 21 Dec · 9:05 AM"


def test_the_card_text_has_only_public_facts():
    t = story_text("Lo-fi night", datetime(2026, 12, 20, 14, 30, tzinfo=UTC), "Hauz Khas", 4)
    assert t == StoryText("Lo-fi night", "Sun 20 Dec · 8:00 PM", "Hauz Khas", "Only 4 seats left")
    assert set(t.__dataclass_fields__) == {
        "title",
        "when",
        "area",
        "seats",
    }  # no field could hold an address
    assert story_text("x", datetime(2026, 1, 1, tzinfo=UTC), None, 3).area == ""


async def _with_cover(party):
    from sqlalchemy import select

    from app.models.party import PartyPhoto

    img = Image.new("RGB", (900, 600), (200, 120, 40))
    buf = io.BytesIO()
    img.save(buf, "WEBP")
    async with SessionLocal() as s:
        photo = (await s.scalars(select(PartyPhoto).where(PartyPhoto.party_id == party.id))).first()
        await get_storage().save(photo.path, buf.getvalue())


async def test_story_is_a_public_png_story_sized_image(client):
    host = await make_user()
    party = await make_party(
        host,
        title="Lo-fi & Board Games Night",
        slug="lofi-night",
        address="12 Secret Lane",
        tiers=[("Regular", 50000, 20, 17)],
    )
    await _with_cover(party)
    r = await client.get("/api/v1/parties/lofi-night/story.png")  # no login needed
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert "max-age" in r.headers["cache-control"]
    img = Image.open(io.BytesIO(r.content))
    assert img.format == "PNG" and img.size == (1080, 1920)
    assert not img.info and b"Secret Lane" not in r.content  # fresh image: no metadata, no address
    # text is drawn below the photo: the photo area contains the cover colour, not text
    assert img.getpixel((540, 100)) == (200, 120, 40) or abs(img.getpixel((540, 100))[0] - 200) < 8


async def test_story_works_without_a_cover_photo_or_file(client):
    host = await make_user()
    await make_party(host, slug="no-photo", photos=0)
    assert (await client.get("/api/v1/parties/no-photo/story.png")).status_code == 200
    await make_party(host, slug="lost-file", photos=1)  # a photo row whose file is missing
    assert (await client.get("/api/v1/parties/lost-file/story.png")).status_code == 200


async def test_story_shows_sold_out_and_long_titles_do_not_break(client):
    host = await make_user()
    party = await make_party(
        host,
        title=("A very long party title that keeps going and going " * 3)[
            :60
        ],  # the API caps titles at 60
        slug="long-one",
        tiers=[("Regular", 100, 5, 5)],
    )
    async with SessionLocal() as s:
        await s.execute(update(TicketTier).where(TicketTier.party_id == party.id).values(sold=5))
        await s.commit()
    assert (await client.get("/api/v1/parties/long-one/story.png")).status_code == 200


@pytest.mark.parametrize(
    "status",
    [
        PartyStatus.draft,
        PartyStatus.in_review,
        PartyStatus.rejected,
        PartyStatus.cancelled,
        PartyStatus.completed,
    ],
)
async def test_unpublished_or_finished_parties_have_no_story(client, status):
    host = await make_user()
    await make_party(
        host,
        slug=f"hidden-{status.value}",
        status=status,
        start_at=datetime.now(UTC) + timedelta(days=1),
    )
    assert (await client.get(f"/api/v1/parties/hidden-{status.value}/story.png")).status_code == 404
    assert (await client.get("/api/v1/parties/nothing-here/story.png")).status_code == 404


async def test_story_styles_change_the_look_but_never_the_facts(client):
    host = await make_user()
    party = await make_party(
        host, slug="styled", address="12 Secret Lane", tiers=[("T", 100, 10, 0)]
    )
    await _with_cover(party)
    below = (20, 1500)  # empty space under the photo, where the background shows
    seen = {}
    for style in ("classic", "violet", "night"):
        r = await client.get(f"/api/v1/parties/styled/story.png?style={style}")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        img = Image.open(io.BytesIO(r.content))
        assert img.size == (1080, 1920) and not img.info and b"Secret Lane" not in r.content
        seen[style] = img.convert("RGB").getpixel(below)
    assert seen["classic"] == (244, 238, 227)  # the app's beige
    r, g, b = seen["violet"]  # the accent gradient: violet at the top, lilac-pink lower down
    assert 167 <= r <= 240 and 139 <= g <= 171 and b >= 249
    assert sum(seen["night"]) < 60  # near black
    default = await client.get("/api/v1/parties/styled/story.png")
    assert Image.open(io.BytesIO(default.content)).convert("RGB").getpixel(below) == seen["classic"]


async def test_an_unknown_story_style_is_refused(client):
    host = await make_user()
    await make_party(host, slug="odd-style")
    assert (await client.get("/api/v1/parties/odd-style/story.png?style=neon")).status_code == 422
