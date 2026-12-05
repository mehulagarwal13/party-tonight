"""Verification by face: three live photos, head turns, a match to the profile picture."""

import uuid
from datetime import timedelta

import pytest
from factories.images import png
from factories.users import auth, make_user
from sqlalchemy import select

from app.adapters.face import FaceInfo, OpenCvFaceEngine, set_face_engine
from app.core import clock
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.enums import ProfileStatus, Role, VerificationStatus
from app.models.profile import Profile
from app.models.verification import FaceChallenge, Verification

URL = "/api/v1/verification/face"


def vec(i: int, mix: float = 0.0) -> tuple[float, ...]:
    """A face signature: `i` picks the person; `mix` blends in a second person (less similar)."""
    return tuple((1.0 if k == i else 0.0) + (mix if k == i + 1 else 0.0) for k in range(128))


def face(yaw=0.0, sig=None, share=0.5, sharp=300.0, score=0.99) -> FaceInfo:
    return FaceInfo(score, share, yaw, sharp, sig or vec(0))


class Scripted:
    """Returns the prepared faces call by call: three live photos, then the profile picture."""

    available = True

    def __init__(self, *answers: list[FaceInfo]) -> None:
        self.answers = list(answers)

    def analyze(self, data: bytes, hint: str | None = None) -> list[FaceInfo]:
        return self.answers.pop(0)


GOOD = [[face(0.0)], [face(0.5)], [face(-0.5)], [face(0.0)]]


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    set_face_engine(None)


async def with_photo(client, **kw):
    user = await make_user(**kw)
    r = await client.put(
        "/api/v1/me/photo", headers=auth(user), files={"file": ("a.png", png(), "image/png")}
    )
    assert r.status_code == 200, r.text
    return user


async def start(client, user):
    r = await client.post(f"{URL}/start", headers=auth(user))
    assert r.status_code == 201, r.text
    return r.json()


async def submit(client, user, challenge, *, frames=3, consent="true"):
    return await client.post(
        f"{URL}/submit",
        headers=auth(user),
        data={"challenge_id": challenge["challenge_id"], "consent": consent},
        files=[("frames", (f"f{i}.png", png(), "image/png")) for i in range(frames)],
    )


async def run(client, user, *answers, **kw):
    set_face_engine(Scripted(*answers))
    return await submit(client, user, await start(client, user), **kw)


async def status_of(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).verification_status


# ---- starting ----


async def test_a_profile_photo_comes_first_and_the_order_of_turns_is_random(client):
    nobody = await make_user()
    r = await client.post(f"{URL}/start", headers=auth(nobody))
    assert r.status_code == 409 and r.json()["code"] == "profile_photo_needed"
    user = await with_photo(client)
    orders = {tuple((await start(client, user))["steps"]) for _ in range(12)}
    assert orders == {("straight", "left", "right"), ("straight", "right", "left")}


async def test_a_challenge_works_once_only_and_only_for_the_person_it_was_made_for(client):
    user = await with_photo(client)
    other = await with_photo(client)
    set_face_engine(Scripted(*GOOD, *GOOD))
    c = await start(client, user)
    assert (await submit(client, other, c)).status_code == 409  # not theirs
    assert (await submit(client, user, c)).status_code == 200
    again = await submit(client, user, c)
    assert again.status_code == 409 and again.json()["code"] in ("challenge_used", "not_needed")


async def test_a_challenge_expires(client):
    user = await with_photo(client)
    set_face_engine(Scripted(*GOOD))
    c = await start(client, user)
    async with SessionLocal() as s:
        row = await s.get(FaceChallenge, uuid.UUID(c["challenge_id"]))
        row.expires_at = clock.utcnow() - timedelta(seconds=1)
        await s.commit()
    r = await submit(client, user, c)
    assert r.status_code == 409 and r.json()["code"] == "challenge_expired"


# ---- passing ----


async def test_three_good_live_photos_that_match_the_profile_verify_at_once(client):
    user = await with_photo(client)
    r = await run(client, user, *GOOD)
    assert r.status_code == 200 and r.json()["status"] == "verified"
    assert await status_of(user) == VerificationStatus.verified
    async with SessionLocal() as s:
        v = (await s.scalars(select(Verification))).one()
        assert v.method == "face" and v.status == VerificationStatus.verified
        assert v.face_embedding and v.face_score and v.face_score > 0.99
        assert v.id_hash is None and v.id_type is None  # no ID number is ever asked for
        assert v.selfie_key is None  # the photos are not kept


async def test_the_status_tells_the_app_what_to_show(client):
    set_face_engine(Scripted())  # not the real engine: its model files are not in the repository
    user = await with_photo(client)
    s = (await client.get("/api/v1/verification/status", headers=auth(user))).json()
    assert (s["method"], s["has_profile_photo"], s["email_verified"], s["face_ready"]) == (
        "face", True, False, True,
    )  # fmt: skip


# ---- failing, and still counting as a try ----


@pytest.mark.parametrize(
    "answers,code",
    [
        ([[]], "no_face"),
        ([[face(), face()]], "many_faces"),
        ([[face(share=0.05)]], "face_too_small"),
        ([[face(sharp=2.0)]], "face_blurry"),
        ([[face(0.45)], [face(0.5)], [face(-0.5)]], "pose_straight"),
        ([[face(0.0)], [face(0.05)], [face(-0.5)]], "pose_turn"),
        ([[face(0.0)], [face(0.5)], [face(0.5)]], "pose_opposite"),
        ([[face(0.0)], [face(0.5, vec(7))], [face(-0.5)]], "not_same_person"),
        ([[face(0.0)], [face(0.5)], [face(-0.5)], []], "profile_photo_unusable"),
        ([[face(0.0)], [face(0.5)], [face(-0.5)], [face(0.0, vec(9))]], "face_mismatch"),
    ],
)
async def test_each_problem_is_named_in_plain_words_and_the_person_stays_unverified(
    client, answers, code
):
    user = await with_photo(client)
    r = await run(client, user, *answers)
    assert r.status_code == 422 and r.json()["code"] == code, r.text
    assert r.json()["message"]
    assert await status_of(user) == VerificationStatus.none
    async with SessionLocal() as s:
        used = (await s.scalars(select(FaceChallenge.used_at))).all()
        assert used[0] is not None  # the try is counted even though it failed


async def test_five_tries_a_day_then_come_back_tomorrow(client):
    user = await with_photo(client)
    for _ in range(5):
        assert (await run(client, user, [])).status_code == 422
    r = await client.post(f"{URL}/start", headers=auth(user))
    assert r.status_code == 429 and r.json()["code"] == "too_many_tries"


async def test_the_person_must_agree_and_send_exactly_three_photos(client):
    user = await with_photo(client)
    set_face_engine(Scripted(*GOOD))
    c = await start(client, user)
    assert (await submit(client, user, c, consent="false")).json()["code"] == "consent_needed"
    two = await submit(client, user, c, frames=2)
    assert two.status_code == 422 and two.json()["code"] == "wrong_photo_count"


# ---- a person decides when the machine is not sure ----


async def test_a_doubtful_match_waits_for_an_admin_who_sees_the_selfie_and_can_decide(client):
    user = await with_photo(client)
    r = await run(
        client, user, [face(0.0)], [face(0.5)], [face(-0.5)], [face(0.0, vec(0, mix=2.0))]
    )  # a score between "no" and "yes"
    assert r.status_code == 200 and r.json()["status"] == "pending", r.text
    assert await status_of(user) == VerificationStatus.pending
    admin = await make_user(role=Role.admin)
    queue = (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json()
    item = queue[0]
    assert item["method"] == "face" and item["selfie"] is True and item["id_photo"] is False
    assert (
        item["profile_photo_url"]
        and item["face_score"]
        and any("compare by eye" in f for f in item["flags"])
    )
    shot = await client.get(f"/api/v1/admin/verifications/{item['id']}/selfie", headers=auth(admin))
    assert shot.status_code == 200
    ok = await client.post(
        f"/api/v1/admin/verifications/{item['id']}/approve", json={}, headers=auth(admin)
    )
    assert ok.status_code == 200, ok.text
    assert await status_of(user) == VerificationStatus.verified
    async with SessionLocal() as s:
        v = (await s.scalars(select(Verification))).one()
        assert v.selfie_key is None and v.face_embedding  # photo gone, signature kept (verified)


async def test_a_rejected_face_loses_its_signature_and_may_try_again(client):
    user = await with_photo(client)
    await run(client, user, [face(0.0)], [face(0.5)], [face(-0.5)], [face(0.0, vec(0, mix=2.0))])
    admin = await make_user(role=Role.admin)
    item = (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json()[0]
    r = await client.post(
        f"/api/v1/admin/verifications/{item['id']}/reject",
        json={"reason": "Different person"},
        headers=auth(admin),
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        v = (await s.scalars(select(Verification))).one()
        assert v.face_embedding is None and v.selfie_key is None
    again = await run(client, user, *GOOD)
    assert again.json()["status"] == "verified"


async def test_a_face_that_belongs_to_another_account_goes_to_an_admin_not_through(client):
    first = await with_photo(client)
    assert (await run(client, first, *GOOD)).json()["status"] == "verified"
    second = await with_photo(client)
    r = await run(client, second, *GOOD)  # the very same face signature
    assert r.json()["status"] == "pending"
    admin = await make_user(role=Role.admin)
    flags = (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json()[0][
        "flags"
    ]
    assert any("another verified account" in f for f in flags)


async def test_a_face_that_matches_a_suspended_account_is_flagged_loudly(client):
    banned = await with_photo(client)
    await run(client, banned, *GOOD)
    async with SessionLocal() as s:
        (await s.get(Profile, banned.id)).status = ProfileStatus.suspended
        await s.commit()
    again = await with_photo(client)
    assert (await run(client, again, *GOOD)).json()["status"] == "pending"
    admin = await make_user(role=Role.admin)
    flags = (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json()[0][
        "flags"
    ]
    assert any("SUSPENDED" in f for f in flags)


async def test_with_no_face_engine_every_request_goes_to_an_admin(client):
    class Off:
        available = False

        def analyze(self, data, hint=None):
            return []

    user = await with_photo(client)
    set_face_engine(Off())
    r = await submit(client, user, await start(client, user))
    assert r.status_code == 200 and r.json()["status"] == "pending"
    s = (await client.get("/api/v1/verification/status", headers=auth(user))).json()
    assert s["face_ready"] is False


# ---- what we no longer collect, and what we erase ----


async def test_id_numbers_are_not_collected_when_verifying_by_face(client):
    user = await make_user()
    r = await client.post(
        "/api/v1/verification/declare",
        headers=auth(user),
        json={"dob": "1998-01-01", "id_type": "aadhaar", "id_number": "1234 5678 9012"},
    )
    assert r.status_code == 422 and r.json()["code"] == "id_not_collected"


async def test_deleting_the_account_erases_the_face_signature(client):
    from factories.users import PASSWORD

    from app.services import profiles

    user = await with_photo(client)
    await run(client, user, *GOOD)
    async with SessionLocal() as s:
        await profiles.delete_account(s, user.id, PASSWORD)
        await s.commit()
    async with SessionLocal() as s:
        v = (await s.scalars(select(Verification))).one()
        assert v.face_embedding is None


# ---- the real engine ----


def test_the_real_engine_loads_and_finds_no_face_in_a_blank_picture():
    engine = OpenCvFaceEngine(get_settings().face_models_dir)
    if not engine.available:
        pytest.skip("run `python -m app.scripts.get_face_models` to test the real engine")
    assert engine.analyze(png()) == []
    assert engine.analyze(b"not an image") == []
