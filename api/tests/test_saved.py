import uuid
from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, ProfileStatus
from app.models.notification import Notification
from app.models.profile import Profile
from app.models.saved import SavedParty
from app.workers.saved_alerts import alert_saved_filling

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
BASE = "/api/v1"


async def test_saving_lists_and_unsaving_work_and_saving_twice_is_harmless(client, freeze_time):
    freeze_time(NOW)
    me = await make_user()
    a = await make_party(await make_user(), start_at=NOW + timedelta(days=3))
    b = await make_party(await make_user(), start_at=NOW + timedelta(days=1))
    for p in (a, b, a):
        assert (await client.put(f"{BASE}/me/saved/{p.id}", headers=auth(me))).status_code == 204
    ids = (await client.get(f"{BASE}/me/saved/ids", headers=auth(me))).json()
    assert sorted(ids) == sorted([str(a.id), str(b.id)])
    cards = (await client.get(f"{BASE}/me/saved", headers=auth(me))).json()["items"]
    assert [c["id"] for c in cards] == [str(b.id), str(a.id)]  # soonest first
    assert (await client.delete(f"{BASE}/me/saved/{a.id}", headers=auth(me))).status_code == 204
    assert (
        await client.delete(f"{BASE}/me/saved/{a.id}", headers=auth(me))
    ).status_code == 204  # fine again
    assert (await client.get(f"{BASE}/me/saved/ids", headers=auth(me))).json() == [str(b.id)]


async def test_saves_are_private_and_need_sign_in(client, freeze_time):
    freeze_time(NOW)
    me, other = await make_user(), await make_user()
    p = await make_party(await make_user(), start_at=NOW + timedelta(days=3))
    await client.put(f"{BASE}/me/saved/{p.id}", headers=auth(me))
    assert (await client.get(f"{BASE}/me/saved/ids", headers=auth(other))).json() == []
    assert (await client.get(f"{BASE}/me/saved")).status_code == 401
    assert (await client.put(f"{BASE}/me/saved/{p.id}")).status_code == 401


async def test_only_live_parties_can_be_saved_and_ended_ones_drop_out(client, freeze_time):
    freeze_time(NOW)
    me, host = await make_user(), await make_user()
    draft = await make_party(host, status=PartyStatus.draft)
    assert (await client.put(f"{BASE}/me/saved/{draft.id}", headers=auth(me))).status_code == 404
    assert (
        await client.put(f"{BASE}/me/saved/{uuid.uuid4()}", headers=auth(me))
    ).status_code == 404
    soon = await make_party(host, start_at=NOW + timedelta(days=1))
    await client.put(f"{BASE}/me/saved/{soon.id}", headers=auth(me))
    async with SessionLocal() as s:
        (await s.get(type(soon), soon.id)).status = PartyStatus.cancelled  # type: ignore[union-attr]
        await s.commit()
    assert (await client.get(f"{BASE}/me/saved", headers=auth(me))).json()["items"] == []
    hidden = await make_party(
        await make_user(status=ProfileStatus.suspended), start_at=NOW + timedelta(days=2)
    )
    assert (await client.put(f"{BASE}/me/saved/{hidden.id}", headers=auth(me))).status_code == 404


async def test_there_is_a_cap_on_how_many_parties_one_person_can_save(
    client, freeze_time, monkeypatch
):
    from app.services import saved

    freeze_time(NOW)
    monkeypatch.setattr(saved, "MAX_SAVED", 2)
    me, host = await make_user(), await make_user()
    parties = [await make_party(host, start_at=NOW + timedelta(days=3)) for _ in range(3)]
    codes = [
        (await client.put(f"{BASE}/me/saved/{p.id}", headers=auth(me))).status_code for p in parties
    ]
    assert codes == [204, 204, 409]


async def test_a_saved_party_that_is_nearly_full_sends_one_alert(freeze_time):
    freeze_time(NOW)
    me, booked, host = await make_user(), await make_user(), await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(hours=30), tiers=[("Regular", 50000, 10, 7)]
    )
    far = await make_party(
        host, start_at=NOW + timedelta(days=9), tiers=[("Regular", 50000, 10, 9)]
    )
    roomy = await make_party(
        host, start_at=NOW + timedelta(hours=30), tiers=[("Regular", 50000, 40, 5)]
    )
    async with SessionLocal() as s:
        for who in (me, booked):
            for p in (party, far, roomy):
                s.add(SavedParty(user_id=who.id, party_id=p.id))
        await s.commit()
    await make_booking(party, booked, status=BookingStatus.confirmed)  # already going: no nudge
    async with SessionLocal() as s:
        assert await alert_saved_filling(s, NOW) == 1
        assert await alert_saved_filling(s, NOW) == 0  # once per person and party
        await s.commit()
    async with SessionLocal() as s:
        (note,) = (
            await s.scalars(
                select(Notification).where(Notification.kind == NotificationKind.saved_filling)
            )
        ).all()
        assert (
            note.user_id == me.id
            and "3 seats" in note.body
            and note.data["party_slug"] == party.slug
        )
    assert Profile  # imported for clarity
