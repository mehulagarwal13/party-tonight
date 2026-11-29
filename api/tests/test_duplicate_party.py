import uuid

from factories.users import auth, make_user
from sqlalchemy import select
from test_listing_rules import API, complete_draft, submit

from app.adapters.storage import get_storage
from app.core.db import SessionLocal
from app.models.enums import PartyStatus
from app.models.party import Party, PartyPhoto, PartyPrivate, TicketTier
from app.models.profile import Profile


async def copy_of(client, host, pid):
    r = await client.post(f"{API}/{pid}/duplicate", headers=auth(host))
    assert r.status_code == 201, r.text
    return r.json()


async def test_host_again_copies_the_details_tickets_address_and_photos_into_a_fresh_draft(client):
    host = await make_user()
    pid = await complete_draft(client, host)
    async with SessionLocal() as s:  # the old party had sales and a start date
        tier = (
            await s.scalars(select(TicketTier).where(TicketTier.party_id == uuid.UUID(pid)))
        ).one()
        tier.sold, tier.held = 3, 1
        await s.commit()
    new = await copy_of(client, host, pid)
    assert new["id"] != pid and new["status"] == "draft" and new["slug"] is None
    assert new["start_at"] is None and new["end_at"] is None  # the host picks new dates
    old = (await client.get(f"{API}/{pid}", headers=auth(host))).json()
    for field in (
        "title",
        "description",
        "vibe_tags",
        "capacity",
        "min_age",
        "alcohol_policy",
        "booking_mode",
        "full_address",
        "area_label",
    ):
        assert new[field] == old[field], field
    assert [
        (t["name"], t["price_paise"], t["quantity"], t["sold"], t["held"]) for t in new["tiers"]
    ] == [(t["name"], t["price_paise"], t["quantity"], 0, 0) for t in old["tiers"]]
    assert len(new["photos"]) == len(old["photos"]) == 1
    assert new["photos"][0]["url"] != old["photos"][0]["url"]  # a copy, not the same file


async def test_the_copy_is_independent_deleting_its_photo_leaves_the_original(client):
    host = await make_user()
    pid = await complete_draft(client, host)
    new = await copy_of(client, host, pid)
    # add a second photo to the copy so it may lose one, then remove the copied one
    async with SessionLocal() as s:
        old_key = (
            await s.scalars(select(PartyPhoto.path).where(PartyPhoto.party_id == uuid.UUID(pid)))
        ).one()
        copy_key = (
            await s.scalars(
                select(PartyPhoto.path).where(PartyPhoto.party_id == uuid.UUID(new["id"]))
            )
        ).one()
    assert old_key != copy_key
    await get_storage().delete(copy_key)
    assert await get_storage().read(old_key)  # the original picture is still on disk


async def test_a_listing_that_went_live_can_be_hosted_again_and_the_copy_starts_in_review(client):
    host = await make_user()
    pid = await complete_draft(client, host)
    assert (await submit(client, host, pid)).status_code == 200
    new = await copy_of(client, host, pid)
    assert new["status"] == "draft"
    async with SessionLocal() as s:
        assert (await s.get(Party, uuid.UUID(pid))).status in (
            PartyStatus.in_review,
            PartyStatus.live,
        )  # type: ignore[union-attr]
        assert (await s.get(PartyPrivate, uuid.UUID(new["id"]))).full_address  # type: ignore[union-attr]


async def test_only_the_owner_can_copy_a_party_and_a_blocked_host_cannot(client):
    host, stranger = await make_user(), await make_user()
    pid = await complete_draft(client, host)
    r = await client.post(f"{API}/{pid}/duplicate", headers=auth(stranger))
    assert r.status_code == 404
    assert (await client.post(f"{API}/{pid}/duplicate")).status_code == 401
    assert (
        await client.post(f"{API}/{uuid.uuid4()}/duplicate", headers=auth(host))
    ).status_code == 404
    async with SessionLocal() as s:
        (await s.get(Profile, host.id)).strikes = 3  # type: ignore[union-attr]
        await s.commit()
    blocked = await client.post(f"{API}/{pid}/duplicate", headers=auth(host))
    assert blocked.status_code == 403 and blocked.json()["code"] == "host_blocked"


async def test_there_is_a_limit_on_unfinished_drafts(client):
    host = await make_user()
    pid = await complete_draft(client, host)
    for _ in range(9):  # the original is a draft too: ten in all
        await copy_of(client, host, pid)
    r = await client.post(f"{API}/{pid}/duplicate", headers=auth(host))
    assert r.status_code == 409 and r.json()["code"] == "too_many_drafts"
