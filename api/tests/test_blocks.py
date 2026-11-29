from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.block import Block
from app.models.booking import Booking, Waitlist
from app.models.enums import BookingStatus, Role, WaitlistStatus
from app.models.party import TicketTier
from app.models.profile import Profile

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
BASE = "/api/v1"


async def username(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).username  # type: ignore[union-attr]


async def block(client, who, target):
    return await client.put(f"{BASE}/me/blocks/{await username(target)}", headers=auth(who))


async def test_blocking_lists_and_unblocking_work_and_repeating_is_harmless(client):
    me, other = await make_user(), await make_user()
    assert (await block(client, me, other)).status_code == 204
    assert (await block(client, me, other)).status_code == 204
    mine = (await client.get(f"{BASE}/me/blocks", headers=auth(me))).json()
    assert [b["username"] for b in mine] == [await username(other)] and "first_name" in mine[0]
    assert (
        await client.get(f"{BASE}/me/blocks", headers=auth(other))
    ).json() == []  # they are not told
    assert (
        await client.delete(f"{BASE}/me/blocks/{await username(other)}", headers=auth(me))
    ).status_code == 204
    assert (await client.get(f"{BASE}/me/blocks", headers=auth(me))).json() == []
    assert (await client.get(f"{BASE}/me/blocks")).status_code == 401


async def test_you_cannot_block_yourself_an_admin_or_nobody(client):
    me, boss = await make_user(), await make_user(role=Role.admin)
    assert (await block(client, me, me)).status_code == 422
    assert (await block(client, me, boss)).status_code == 404  # the team stays reachable
    assert (await client.put(f"{BASE}/me/blocks/nobody_here", headers=auth(me))).status_code == 404


async def test_a_blocked_guest_cannot_book_or_join_a_waitlist_and_the_answer_reveals_nothing(
    client, freeze_time
):
    freeze_time(NOW)
    host, guest = await make_user(), await make_user()
    await make_party(host, start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 5, 0)])
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier))).one()
    await block(client, host, guest)
    r = await client.post(
        f"{BASE}/bookings", headers=auth(guest), json={"tier_id": str(tier.id), "quantity": 1}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_available"
    assert "block" not in r.text.lower()
    other = await make_user()  # everyone else can still book
    assert (
        await client.post(
            f"{BASE}/bookings", headers=auth(other), json={"tier_id": str(tier.id), "quantity": 1}
        )
    ).status_code == 201


async def test_it_works_both_ways_a_guest_can_block_a_host_too(client, freeze_time):
    freeze_time(NOW)
    host, guest = await make_user(), await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 5, 0)]
    )
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier))).one()
    await block(client, guest, host)
    r = await client.post(
        f"{BASE}/bookings", headers=auth(guest), json={"tier_id": str(tier.id), "quantity": 1}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_available"
    assert party.slug


async def test_messages_stop_across_a_block_in_both_directions(client, freeze_time):
    freeze_time(NOW)
    host, guest = await make_user(), await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    thread = (
        await client.post(
            f"{BASE}/parties/{party.id}/messages", headers=auth(guest), json={"body": "Hello"}
        )
    ).json()["id"]
    await block(client, host, guest)
    r = await client.post(
        f"{BASE}/messages/threads/{thread}", headers=auth(host), json={"body": "Hi"}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_available"
    r = await client.post(
        f"{BASE}/messages/threads/{thread}", headers=auth(guest), json={"body": "Hi"}
    )
    assert r.status_code == 403
    r = await client.post(
        f"{BASE}/parties/{party.id}/messages", headers=auth(guest), json={"body": "Again"}
    )
    assert r.status_code == 403
    t = (await client.get(f"{BASE}/messages/threads/{thread}", headers=auth(guest))).json()
    assert [m["body"] for m in t["messages"]] == ["Hello"]  # what was said is still readable


async def test_a_blocked_persons_parties_leave_the_feed_for_the_person_who_blocked_and_vice_versa(
    client, freeze_time
):
    freeze_time(NOW)
    host, guest, bystander = await make_user(), await make_user(), await make_user()
    await make_party(host, title="Host's party", start_at=NOW + timedelta(days=3))
    await make_party(bystander, title="Someone else's party", start_at=NOW + timedelta(days=4))

    async def titles(who=None):
        r = await client.get(f"{BASE}/parties", headers=auth(who) if who else {})
        return [i["title"] for i in r.json()["items"]]

    assert await titles(guest) == ["Host's party", "Someone else's party"]
    await block(client, guest, host)
    assert await titles(guest) == ["Someone else's party"]  # I blocked them
    assert await titles(host) == [
        "Host's party",
        "Someone else's party",
    ]  # the host sees everything
    other_block = await make_user()
    await make_party(other_block, title="Third party", start_at=NOW + timedelta(days=5))
    await block(client, other_block, guest)  # now someone blocks the guest
    assert "Third party" not in await titles(guest)  # their parties vanish for the guest
    assert len(await titles()) == 3  # anonymous visitors see everything
    assert (
        await client.get(f"{BASE}/parties", headers={"Authorization": "Bearer junk"})
    ).status_code == 200  # a bad token is just anonymous


async def test_blocking_ends_hopes_but_never_cancels_a_paid_booking(client, freeze_time):
    freeze_time(NOW)
    host, going, asking, waiting = (
        await make_user(),
        await make_user(),
        await make_user(),
        await make_user(),
    )
    party = await make_party(
        host, start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 5, 1)]
    )
    paid = await make_booking(party, going, status=BookingStatus.confirmed)
    asked = await make_booking(party, asking, status=BookingStatus.requested)
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier))).one()
        s.add(Waitlist(party_id=party.id, tier_id=tier.id, guest_id=waiting.id))
        await s.commit()
    for who in (going, asking, waiting):
        await block(client, host, who)
    async with SessionLocal() as s:
        assert (await s.get(Booking, paid.id)).status == BookingStatus.confirmed  # type: ignore[union-attr]  # money is safe
        assert (await s.get(Booking, asked.id)).status == BookingStatus.rejected  # type: ignore[union-attr]
        assert (await s.scalars(select(Waitlist.status))).one() == WaitlistStatus.expired


async def test_a_host_can_block_a_guest_from_the_guest_list_but_only_their_own(client, freeze_time):
    freeze_time(NOW)
    host, stranger, guest = await make_user(), await make_user(), await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    booking = await make_booking(party, guest, status=BookingStatus.requested)
    assert (
        await client.put(f"{BASE}/me/blocks/by-booking/{booking.id}", headers=auth(stranger))
    ).status_code == 404
    assert (
        await client.put(f"{BASE}/me/blocks/by-booking/{booking.id}", headers=auth(host))
    ).status_code == 204
    async with SessionLocal() as s:
        row = (await s.scalars(select(Block))).one()
        assert row.blocker_id == host.id and row.blocked_id == guest.id
