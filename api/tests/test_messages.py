"""Guest-host messages: private to the two people, safe by default, and calm about alerts."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, ProfileStatus
from app.models.message import Conversation
from app.models.notification import Notification
from app.models.profile import Profile
from app.services.messages import has_contact_details

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
BASE = "/api/v1"


async def world(freeze_time):
    freeze_time(NOW)
    host, guest = await make_user(username="the_host"), await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    return host, guest, party


async def say(client, who, party, text):
    return await client.post(
        f"{BASE}/parties/{party.id}/messages", headers=auth(who), json={"body": text}
    )


async def reply(client, who, thread, text):
    return await client.post(
        f"{BASE}/messages/threads/{thread}", headers=auth(who), json={"body": text}
    )


async def test_a_guest_asks_the_host_and_both_can_read_the_thread(client, freeze_time):
    host, guest, party = await world(freeze_time)
    r = await say(client, guest, party, "Is there parking nearby?")
    assert r.status_code == 201
    thread = r.json()["id"]
    assert (
        await reply(client, host, thread, "Yes, a street car park two minutes away.")
    ).status_code == 204
    await say(client, guest, party, "Great, thanks!")
    for who, host_side in ((guest, False), (host, True)):
        t = (await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(who))).json()
        assert [m["body"] for m in t["messages"]] == [
            "Is there parking nearby?",
            "Yes, a street car park two minutes away.",
            "Great, thanks!",
        ]
        assert [m["mine"] for m in t["messages"]] == (
            [False, True, False] if host_side else [True, False, True]
        )
        assert t["party_title"] == party.title and t["i_am_host"] is host_side
    assert (
        await client.get(f"{BASE}/messages/by-party/{party.id}", headers=auth(guest))
    ).json() == {"id": thread}


async def test_only_the_two_people_can_see_a_thread(client, freeze_time):
    host, guest, party = await world(freeze_time)
    thread = (await say(client, guest, party, "Hello host")).json()["id"]
    snoop = await make_user()
    assert (
        await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(snoop))
    ).status_code == 404
    assert (await reply(client, snoop, thread, "boo")).status_code == 404
    assert (await client.get(f"{BASE}/messages/threads/{thread}")).status_code == 401
    other_host = await make_user()
    assert (
        await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(other_host))
    ).status_code == 404
    assert (await client.get(f"{BASE}/messages/threads", headers=auth(snoop))).json() == []
    assert (
        await client.get(f"{BASE}/messages/by-party/{party.id}", headers=auth(snoop))
    ).json() == {"id": None}


async def test_the_other_side_only_ever_sees_a_first_name_and_photo(client, freeze_time):
    host, guest, party = await world(freeze_time)
    thread = (await say(client, guest, party, "Hi")).json()["id"]
    r = await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(host))
    for secret in ("@example.com", "dob", "phone", "username", "full_name", "the_host"):
        assert secret not in r.text
    assert r.json()["other_first_name"] == "User"


@pytest.mark.parametrize(
    "text",
    [
        "call me on 98765 43210",
        "+91 98765-43210",
        "mail me a@b.com",
        "see https://x.example/y",
        "add me on whatsapp",
        "my site is www.thing.co",
        "dm on Telegram",
    ],
)
async def test_contact_details_are_held_back_until_the_booking_is_confirmed(
    client, freeze_time, text
):
    host, guest, party = await world(freeze_time)
    r = await say(client, guest, party, text)
    assert r.status_code == 422 and r.json()["code"] == "contact_info_blocked"
    assert (
        await client.get(f"{BASE}/messages/threads", headers=auth(guest))
    ).json() == []  # nothing was sent


async def test_once_confirmed_contact_details_may_be_shared_by_either_side(client, freeze_time):
    host, guest, party = await world(freeze_time)
    thread = (await say(client, guest, party, "Hi, any tips for finding it?")).json()["id"]
    assert (await reply(client, host, thread, "ring 98765 43210")).status_code == 422  # not yet
    await make_booking(party, guest, status=BookingStatus.confirmed)
    t = (await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(guest))).json()
    assert t["can_share_contact"] is True
    assert (await reply(client, host, thread, "ring 98765 43210 at the gate")).status_code == 204
    assert (await say(client, guest, party, "ok, I will message on whatsapp")).status_code == 201


def test_ordinary_sentences_are_not_mistaken_for_contact_details():
    for fine in [
        "Doors open at 7:30, bring a board game",
        "Is it OK if we arrive at 9 or 10?",
        "Around 15 people, 3 rooms",
        "Is there parking?",
        "Bring 2 friends, 25+ only",
    ]:
        assert not has_contact_details(fine), fine


async def test_a_host_cannot_message_themselves_and_only_live_or_finished_parties_take_questions(
    client, freeze_time
):
    host, guest, party = await world(freeze_time)
    r = await say(client, host, party, "note to self")
    assert r.status_code == 403
    draft = await make_party(host, status=PartyStatus.draft)
    assert (await say(client, guest, draft, "hello?")).status_code == 404
    assert (
        await say(client, guest, type("P", (), {"id": uuid.uuid4()})(), "hello?")
    ).status_code == 404


async def test_the_phone_gate_applies_when_trust_gates_are_on(client, freeze_time, monkeypatch):
    host, guest, party = await world(freeze_time)
    monkeypatch.setattr(get_settings(), "enforce_trust_gates", True)
    r = await say(client, guest, party, "hello")
    assert r.status_code == 403 and r.json()["code"] == "not_verified"
    verified = await make_user(phone_verified=True)
    assert (await say(client, verified, party, "hello")).status_code == 201


async def test_the_recipient_gets_one_alert_per_burst_and_unread_counts_clear_on_reading(
    client, freeze_time
):
    host, guest, party = await world(freeze_time)
    thread = (await say(client, guest, party, "one")).json()["id"]
    await say(client, guest, party, "two")
    await say(client, guest, party, "three")
    async with SessionLocal() as s:
        alerts = (
            await s.scalars(
                select(Notification).where(
                    Notification.user_id == host.id,
                    Notification.kind == NotificationKind.new_message,
                )
            )
        ).all()
        assert (
            len(alerts) == 1 and "three" not in alerts[0].body
        )  # one nudge, no message text in it
        assert alerts[0].data["conversation_id"] == thread
    assert (await client.get(f"{BASE}/messages/unread", headers=auth(host))).json() == {"count": 3}
    rows = (await client.get(f"{BASE}/messages/threads", headers=auth(host))).json()
    assert (
        rows[0]["unread"] == 3
        and rows[0]["last_message"] == "three"
        and rows[0]["i_am_host"] is True
    )
    await client.get(
        f"{BASE}/messages/threads/{thread}", headers=auth(host)
    )  # opening marks it read
    assert (await client.get(f"{BASE}/messages/unread", headers=auth(host))).json() == {"count": 0}
    await say(client, guest, party, "four")  # a new burst alerts again
    async with SessionLocal() as s:
        count = len(
            (
                await s.scalars(
                    select(Notification).where(
                        Notification.user_id == host.id,
                        Notification.kind == NotificationKind.new_message,
                    )
                )
            ).all()
        )
    assert count == 2
    assert (await client.get(f"{BASE}/messages/unread", headers=auth(guest))).json() == {"count": 0}


async def test_messages_are_limited_per_minute_and_a_thread_has_a_cap(
    client, freeze_time, monkeypatch
):
    host, guest, party = await world(freeze_time)
    codes = [(await say(client, guest, party, f"message {i}")).status_code for i in range(22)]
    assert codes[:20] == [201] * 20 and codes[20:] == [429, 429]
    from app.services import messages

    monkeypatch.setattr(messages, "MAX_MESSAGES", 20)
    freeze_time(NOW + timedelta(minutes=5))
    from app.core import ratelimit

    ratelimit.reset_all()
    full = await say(client, guest, party, "one too many")
    assert full.status_code == 409 and full.json()["code"] == "thread_full"


async def test_a_guest_may_start_only_so_many_new_threads_a_day(client, freeze_time):
    freeze_time(NOW)
    guest = await make_user()
    results = []
    for _ in range(17):
        party = await make_party(await make_user(), start_at=NOW + timedelta(days=3))
        results.append((await say(client, guest, party, "hi")).status_code)
    assert results[:15] == [201] * 15 and results[15:] == [429, 429]


async def test_a_suspended_person_cannot_message_and_a_former_member_shows_as_such(
    client, freeze_time
):
    host, guest, party = await world(freeze_time)
    thread = (await say(client, guest, party, "hello")).json()["id"]
    async with SessionLocal() as s:
        (await s.get(Profile, guest.id)).status = ProfileStatus.deleted  # type: ignore[union-attr]
        await s.commit()
    t = (await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(host))).json()
    assert t["other_first_name"] == "Former member" and t["other_photo_url"] is None
    assert (
        await say(client, guest, party, "still here?")
    ).status_code == 401  # the account is gone


async def test_one_thread_per_guest_and_party_even_when_asked_twice_at_once(client, freeze_time):
    import asyncio

    host, guest, party = await world(freeze_time)
    await asyncio.gather(say(client, guest, party, "first"), say(client, guest, party, "second"))
    async with SessionLocal() as s:
        assert len((await s.scalars(select(Conversation))).all()) == 1


async def test_messages_sent_at_the_same_instant_keep_their_order(client, freeze_time):
    """The clock is frozen, so every message has the same timestamp: the order is still exact."""
    host, guest, party = await world(freeze_time)
    thread = (await say(client, guest, party, "m1")).json()["id"]
    sent = ["m1"]
    for i in range(2, 9):
        who_sends = host if i % 2 == 0 else guest
        if who_sends is host:
            await reply(client, host, thread, f"m{i}")
        else:
            await say(client, guest, party, f"m{i}")
        sent.append(f"m{i}")
    for _ in range(3):
        t = (await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(guest))).json()
        assert [m["body"] for m in t["messages"]] == sent
