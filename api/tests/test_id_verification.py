"""Identity checks with evidence: ID number fingerprint, private photos, duplicate and ban-evasion
blocks, and photos deleted once a request is decided."""

import pytest
from factories.images import png
from factories.users import auth, make_user
from sqlalchemy import select

from app.adapters.storage import get_storage
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import ProfileStatus, Role, VerificationStatus
from app.models.profile import Profile
from app.models.verification import Verification

AADHAAR = "1234 5678 9012"
BASE = "/api/v1"


@pytest.fixture(autouse=True)
def evidence_required(monkeypatch):
    monkeypatch.setattr(get_settings(), "verification_method", "id")  # these test the ID way
    monkeypatch.setattr(get_settings(), "require_id_evidence", True)


def body(number=AADHAAR, kind="aadhaar"):
    return {"dob": "1998-01-01", "id_type": kind, "id_number": number}


async def declare(client, user, **kw):
    return await client.post(f"{BASE}/verification/declare", headers=auth(user), json=body(**kw))


async def upload(client, user, kind, data=None):
    return await client.put(
        f"{BASE}/verification/{kind}",
        headers=auth(user),
        files={"file": ("p.png", data or png(), "image/png")},
    )


async def full_request(client, user, **kw):
    assert (await declare(client, user, **kw)).status_code == 201
    assert (await upload(client, user, "id-photo")).status_code == 200
    assert (await upload(client, user, "selfie")).status_code == 200


async def pending_id(user):
    async with SessionLocal() as s:
        return (
            (await s.scalars(select(Verification).where(Verification.user_id == user.id))).one().id
        )


async def approve(client, admin, vid):
    return await client.post(f"{BASE}/admin/verifications/{vid}/approve", headers=auth(admin))


async def test_the_id_number_and_type_are_required_and_validated(client):
    user = await make_user()
    r = await client.post(
        f"{BASE}/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
    )
    assert r.status_code == 422 and "id_number" in r.json()["fields"]
    for kind, number in (("aadhaar", "12345"), ("pan", "1234567890"), ("passport", "ZZ")):
        r = await declare(client, user, number=number, kind=kind)
        assert r.status_code == 422 and "id_number" in r.json()["fields"], (kind, number)
    assert (await declare(client, user, number="abcde1234f", kind="pan")).status_code == 201


async def test_the_request_gives_a_code_to_hold_and_tracks_the_two_photos(client):
    user = await make_user()
    r = await declare(client, user)
    out = r.json()
    assert len(out["challenge"]) == 6 and out["id_photo"] is False and out["selfie"] is False
    r = await upload(client, user, "id-photo")
    assert r.json()["id_photo"] is True and r.json()["selfie"] is False
    r = await upload(client, user, "selfie")
    assert r.json()["selfie"] is True and r.json()["challenge"] == out["challenge"]


async def test_the_number_itself_is_never_stored(client):
    user = await make_user()
    await declare(client, user)
    async with SessionLocal() as s:
        v = (await s.scalars(select(Verification))).one()
        stored = " ".join(str(c) for c in (v.id_hash, v.id_type, v.challenge, v.declared_dob))
    assert "123456789012" not in stored and v.id_hash and len(v.id_hash) == 64


async def test_photos_need_an_open_request_and_a_real_image(client):
    user = await make_user()
    r = await upload(client, user, "selfie")
    assert r.status_code == 409 and r.json()["code"] == "no_request"
    await declare(client, user)
    r = await upload(client, user, "selfie", b"not an image")
    assert r.status_code == 415
    r = await client.put(f"{BASE}/verification/selfie")
    assert r.status_code == 401


async def test_an_admin_cannot_approve_without_both_photos(client):
    user, admin = await make_user(), await make_user(role=Role.admin)
    await declare(client, user)
    vid = await pending_id(user)
    r = await approve(client, admin, vid)
    assert r.status_code == 409 and r.json()["code"] == "no_evidence"
    await upload(client, user, "id-photo")
    assert (await approve(client, admin, vid)).json()["code"] == "no_evidence"  # selfie missing
    await upload(client, user, "selfie")
    assert (await approve(client, admin, vid)).status_code == 200


async def test_the_photos_are_private_and_admin_only_and_every_look_is_audited(client):
    user, admin, other = await make_user(), await make_user(role=Role.admin), await make_user()
    await full_request(client, user)
    vid = await pending_id(user)
    url = f"{BASE}/admin/verifications/{vid}/id-photo"
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, headers=auth(other))).status_code == 403
    assert (await client.get(url, headers=auth(user))).status_code == 403  # not even the owner
    r = await client.get(url, headers=auth(admin))
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert r.headers["cache-control"] == "no-store" and r.content[:4] == b"RIFF"
    async with SessionLocal() as s:
        assert (await s.scalars(select(AuditLog.action))).all() == ["verification.view_evidence"]
    # nothing is reachable through the public /media route
    async with SessionLocal() as s:
        key = (await s.get(Verification, vid)).id_photo_key  # type: ignore[union-attr]
    assert (await client.get(f"/media/{key}")).status_code == 404


async def test_photos_are_deleted_when_the_request_is_decided(client):
    approved, rejected = await make_user(), await make_user()
    admin = await make_user(role=Role.admin)
    await full_request(client, approved)
    await full_request(client, rejected, number="9876 5432 1098")
    keys = []
    async with SessionLocal() as s:
        for v in (await s.scalars(select(Verification))).all():
            keys += [v.id_photo_key, v.selfie_key]
    storage = get_storage()
    for key in keys:
        assert await storage.read(key, private=True)
    await approve(client, admin, await pending_id(approved))
    r = await client.post(
        f"{BASE}/admin/verifications/{await pending_id(rejected)}/reject",
        headers=auth(admin),
        json={"reason": "Selfie does not match"},
    )
    assert r.status_code == 200
    for key in keys:
        with pytest.raises(FileNotFoundError):
            await storage.read(key, private=True)
    async with SessionLocal() as s:
        for v in (await s.scalars(select(Verification))).all():
            assert (
                v.id_photo_key is None and v.selfie_key is None and v.id_hash
            )  # fingerprint stays


async def test_one_id_cannot_verify_two_accounts(client):
    first, second, admin = await make_user(), await make_user(), await make_user(role=Role.admin)
    await full_request(client, first)
    assert (await approve(client, admin, await pending_id(first))).status_code == 200
    r = await declare(client, second, number="1234-5678-9012")  # same ID, different formatting
    assert r.status_code == 409 and r.json()["code"] == "id_in_use"


async def test_two_waiting_requests_with_the_same_id_cannot_both_be_approved(client):
    a, b, admin = await make_user(), await make_user(), await make_user(role=Role.admin)
    await full_request(client, a)
    await full_request(client, b)
    queue = (await client.get(f"{BASE}/admin/verifications", headers=auth(admin))).json()
    assert all("The same ID is in another waiting request" in row["flags"] for row in queue)
    assert (await approve(client, admin, await pending_id(a))).status_code == 200
    r = await approve(client, admin, await pending_id(b))
    assert r.status_code == 409 and r.json()["code"] == "duplicate_identity"
    async with SessionLocal() as s:  # the loser stays pending, not verified
        assert (await s.get(Profile, b.id)).verification_status == VerificationStatus.pending  # type: ignore[union-attr]


async def test_a_suspended_persons_id_cannot_be_used_again(client):
    banned, evader, admin = await make_user(), await make_user(), await make_user(role=Role.admin)
    await full_request(client, banned)
    await approve(client, admin, await pending_id(banned))
    await client.post(
        f"{BASE}/admin/users/{banned.id}/suspend",
        headers=auth(admin),
        json={"reason": "Fraud ring"},
    )
    r = await declare(client, evader)
    assert r.status_code == 403 and r.json()["code"] == "id_not_accepted"
    assert "suspended" not in r.text.lower() and "banned" not in r.text.lower()


async def test_a_flag_warns_the_reviewer_about_an_approved_then_suspended_accounts_id(client):
    """Both asked with the same ID; one was approved and later banned. The other is flagged."""
    banned, other, admin = await make_user(), await make_user(), await make_user(role=Role.admin)
    await full_request(client, banned)
    await full_request(client, other)
    assert (await approve(client, admin, await pending_id(banned))).status_code == 200
    async with SessionLocal() as s:
        (await s.get(Profile, banned.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        await s.commit()
    queue = (await client.get(f"{BASE}/admin/verifications", headers=auth(admin))).json()
    name = await profile_name(other)
    mine = next(r for r in queue if r["username"] == name)
    assert "This ID was used by a suspended account" in mine["flags"]
    r = await approve(client, admin, await pending_id(other))
    assert r.status_code == 409 and r.json()["code"] == "duplicate_identity"


async def test_typing_someone_elses_number_cannot_block_or_ban_the_real_owner(client):
    """A request that was never approved proves nothing about who owns the number."""
    squatter, owner = await make_user(), await make_user()
    await full_request(client, squatter)  # pending, never approved
    async with SessionLocal() as s:
        (await s.get(Profile, squatter.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        await s.commit()
    r = await declare(client, owner)  # the real owner can still apply
    assert r.status_code == 201


async def test_the_reviewer_sees_the_last_digits_to_compare_with_the_photo(client):
    user, admin = await make_user(), await make_user(role=Role.admin)
    await full_request(client, user, number="1234 5678 9012")
    (row,) = (await client.get(f"{BASE}/admin/verifications", headers=auth(admin))).json()
    assert row["id_last4"] == "9012" and "1234" not in str(row["id_last4"])


async def profile_name(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).username  # type: ignore[union-attr]


async def test_the_review_queue_shows_what_the_reviewer_needs(client):
    user, admin = await make_user(phone_verified=True), await make_user(role=Role.admin)
    await full_request(client, user)
    (row,) = (await client.get(f"{BASE}/admin/verifications", headers=auth(admin))).json()
    assert row["id_type"] == "aadhaar" and len(row["challenge"]) == 6
    assert row["id_photo"] and row["selfie"] and row["phone_verified"] and row["flags"] == []
    assert "id_hash" not in row and "id_number" not in row


async def test_a_rejected_person_can_try_again_with_fresh_photos(client):
    user, admin = await make_user(), await make_user(role=Role.admin)
    await full_request(client, user)
    vid = await pending_id(user)
    await client.post(
        f"{BASE}/admin/verifications/{vid}/reject",
        headers=auth(admin),
        json={"reason": "Blurry ID"},
    )
    status = (await client.get(f"{BASE}/verification/status", headers=auth(user))).json()
    assert status["status"] == "rejected" and status["reason"] == "Blurry ID"
    assert status["challenge"] is None and status["id_photo"] is False
    r = await declare(client, user)
    assert r.status_code == 201 and r.json()["challenge"] != ""
    async with SessionLocal() as s:
        assert len((await s.scalars(select(Verification))).all()) == 2
