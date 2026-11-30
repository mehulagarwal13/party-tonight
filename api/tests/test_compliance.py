import json
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user

from app.core.db import SessionLocal
from app.models.enums import PartyStatus, ProfileStatus
from app.models.message import Conversation, Message

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def test_my_data_export_has_my_things_and_nobody_elses(client):
    host = await make_user(username="hosty", is_host=True, full_name="Hosty McHost")
    me = await make_user(username="me_me", full_name="Meera Shah")
    other = await make_user(username="otherguy", full_name="Secret Surname")
    party = await make_party(host, title="Jazz night", start_at=NOW + timedelta(days=2))
    await make_booking(party, me)
    await make_booking(party, other)
    async with SessionLocal() as s:
        convo = Conversation(party_id=party.id, guest_id=me.id, host_id=host.id, message_count=2)
        s.add(convo)
        await s.flush()
        s.add(Message(conversation_id=convo.id, sender_id=me.id, body="Is there parking?", seq=1))
        s.add(
            Message(conversation_id=convo.id, sender_id=host.id, body="Host private reply", seq=2)
        )
        await s.commit()
    await client.put("/api/v1/me/following/hosty", headers=auth(me))
    await client.put("/api/v1/me/blocks/otherguy", headers=auth(me))
    r = await client.get("/api/v1/me/export", headers=auth(me))
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    data = json.loads(r.text)
    assert data["profile"]["full_name"] == "Meera Shah" and data["account"]["email"].endswith(
        "@example.com"
    )
    assert [b["party"] for b in data["bookings"]] == ["Jazz night"]
    assert [m["text"] for m in data["messages_you_sent"]] == ["Is there parking?"]
    assert data["hosts_you_follow"] == ["hosty"] and data["people_you_blocked"] == ["otherguy"]
    text = r.text
    for leaked in ("Secret Surname", "Host private reply", "Hosty McHost"):
        assert leaked not in text
    assert "password" not in text.lower() and "dob" not in data["profile"]


async def test_the_export_is_limited_and_needs_a_signed_in_person(client):
    me = await make_user()
    assert (await client.get("/api/v1/me/export")).status_code == 401
    for _ in range(5):
        assert (await client.get("/api/v1/me/export", headers=auth(me))).status_code == 200
    assert (await client.get("/api/v1/me/export", headers=auth(me))).status_code == 429


async def test_the_sitemap_lists_public_upcoming_parties_and_nothing_else(client):
    host = await make_user()
    live = await make_party(host, title="Open", start_at=NOW + timedelta(days=2))
    await make_party(host, title="Draft", status=PartyStatus.draft)
    await make_party(host, title="Review", status=PartyStatus.in_review)
    await make_party(
        host, title="Over", status=PartyStatus.completed, start_at=NOW - timedelta(days=3)
    )
    banned = await make_user(status=ProfileStatus.suspended)
    await make_party(banned, title="Banned", start_at=NOW + timedelta(days=2))
    r = await client.get("/api/v1/seo/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    locs = [
        e.text
        for e in ET.fromstring(r.text).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
    ]
    assert any(loc.endswith(f"/p/{live.slug}") for loc in locs)
    assert sum("/p/" in loc for loc in locs) == 1
    assert any(loc.endswith("/help") for loc in locs)
    assert not any(x in r.text for x in ("Secret Lane", "/admin", "/host/", "/me"))


async def test_robots_keeps_crawlers_out_of_private_screens_and_points_at_the_sitemap(client):
    r = await client.get("/api/v1/seo/robots.txt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    for line in ("Disallow: /api/", "Disallow: /admin", "Disallow: /tickets", "Disallow: /door/"):
        assert line in r.text
    assert r.text.strip().splitlines()[-1].startswith("Sitemap: http")
