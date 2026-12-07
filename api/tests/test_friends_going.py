"""Friends going: people who follow each other see which parties the other is going to."""

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user

from app.models.enums import BookingStatus


async def follow(client, who, username):
    r = await client.put(f"/api/v1/me/following/{username}", headers=auth(who))
    assert r.status_code == 204, r.text


async def friends(client, who, party):
    r = await client.get(f"/api/v1/parties/{party.id}/friends", headers=auth(who))
    assert r.status_code == 200, r.text
    return [p["username"] for p in r.json()]


async def test_only_mutual_follows_with_a_ticket_show_and_anyone_can_switch_it_off(client):
    host = await make_user(is_host=True)
    party = await make_party(host)
    me = await make_user(username="me")
    asha, ben, cat = [await make_user(username=n) for n in ("asha", "ben", "cat")]
    for f in (asha, ben, cat):
        await make_booking(party, f)
    await follow(client, me, "asha")
    await follow(client, asha, "me")  # friends
    await follow(client, me, "ben")  # ben does not follow me back
    await follow(client, cat, "me")  # nor do I follow cat
    assert await friends(client, me, party) == ["asha"]

    r = await client.put("/api/v1/me/share-going", json={"enabled": False}, headers=auth(asha))
    assert r.status_code == 204
    assert await friends(client, me, party) == []
    me_out = (await client.get("/api/v1/me", headers=auth(asha))).json()
    assert me_out["share_going"] is False


async def test_a_cancelled_ticket_or_a_block_hides_a_friend(client):
    host = await make_user(is_host=True)
    party = await make_party(host)
    me, dev = await make_user(username="me"), await make_user(username="dev")
    await follow(client, me, "dev")
    await follow(client, dev, "me")
    await make_booking(party, dev, status=BookingStatus.cancelled_by_guest)
    assert await friends(client, me, party) == []
    other = await make_party(host)
    await make_booking(other, dev)
    assert await friends(client, me, other) == ["dev"]
    r = await client.put("/api/v1/me/blocks/dev", headers=auth(me))
    assert r.status_code in (200, 204), r.text
    assert await friends(client, me, other) == []
    assert (await client.get(f"/api/v1/parties/{other.id}/friends")).status_code == 401
