import io
from datetime import UTC, date, datetime

from factories.images import png
from factories.users import auth, make_user
from PIL import Image

from app.models.enums import ProfileStatus
from app.schemas.profile import PublicProfileOut
from app.services.profiles import age_range


def test_age_ranges():
    assert [age_range(a) for a in (18, 21, 22, 25, 26, 30, 31, 60)] == [
        "18-21", "18-21", "22-25", "22-25", "26-30", "26-30", "31+", "31+",
    ]  # fmt: skip


async def test_me_requires_login(client):
    assert (await client.get("/api/v1/me")).status_code == 401


async def test_get_and_update_me(client):
    u = await make_user(email="m@example.com", username="mia")
    me = (await client.get("/api/v1/me", headers=auth(u))).json()
    assert me["email"] == "m@example.com" and me["username"] == "mia" and me["photo_url"] is None
    r = await client.patch(
        "/api/v1/me",
        headers=auth(u),
        json={
            "bio": "Board games",
            "interests": ["Chess", " chess ", "Jazz", "Chess"],
            "city": "Delhi",
        },
    )
    assert r.status_code == 200
    assert r.json()["interests"] == ["Chess", "chess", "Jazz"] and r.json()["city"] == "Delhi"
    # a patch only touches the fields it sends
    r = await client.patch("/api/v1/me", headers=auth(u), json={"bio": "New"})
    assert r.json()["bio"] == "New" and r.json()["city"] == "Delhi"
    # city can be cleared with an explicit null
    r = await client.patch("/api/v1/me", headers=auth(u), json={"city": None})
    assert r.json()["city"] is None


async def test_patch_validation_and_immutable_fields(client):
    u = await make_user()
    r = await client.patch(
        "/api/v1/me", headers=auth(u), json={"bio": "x" * 501, "gender": "robot"}
    )
    assert r.status_code == 422 and {"bio", "gender"} <= set(r.json()["fields"])
    # username, dob and role are not editable: unknown fields are ignored, nothing changes
    before = (await client.get("/api/v1/me", headers=auth(u))).json()
    await client.patch(
        "/api/v1/me",
        headers=auth(u),
        json={"username": "hacker", "dob": "1990-01-01", "role": "admin"},
    )
    after = (await client.get("/api/v1/me", headers=auth(u))).json()
    assert before["username"] == after["username"] and before["dob"] == after["dob"]


async def test_public_profile_exposes_only_safe_fields(client, freeze_time):
    freeze_time(datetime(2026, 5, 1, tzinfo=UTC))
    u = await make_user(username="asha_k", dob=date(2001, 3, 1))  # 25
    r = await client.get("/api/v1/u/Asha_K")  # no auth, case-insensitive
    assert r.status_code == 200
    body = r.json()
    assert set(body) == set(PublicProfileOut.model_fields)  # exact key set
    assert body["first_name"] == "User" and body["age_range"] == "22-25"
    text = r.text
    for secret in ("2001", "email", "dob", "full_name", "strikes", "phone", str(u.id)):
        assert secret not in text


async def test_public_profile_shows_a_verified_flag_and_nothing_about_how(client):
    await make_user(username="real_one", verified=True)
    await make_user(username="not_yet")
    real = (await client.get("/api/v1/u/real_one")).json()
    new = (await client.get("/api/v1/u/not_yet")).json()
    assert real["verified"] is True and new["verified"] is False
    assert "verification" not in str(real) and "id_" not in str(real)


async def test_public_profile_hides_missing_and_suspended(client):
    await make_user(username="gone", status=ProfileStatus.suspended)
    assert (await client.get("/api/v1/u/gone")).status_code == 404
    assert (await client.get("/api/v1/u/nobody")).status_code == 404


async def test_photo_upload_is_validated_cleaned_and_served(client, tmp_path):
    u = await make_user(username="pic")
    r = await client.put(
        "/api/v1/me/photo",
        headers=auth(u),
        files={"file": ("a.png", png((2000, 1000), exif=True), "image/png")},
    )
    assert r.status_code == 200
    url = r.json()["photo_url"]
    assert url.startswith("/media/avatars/") and "?v=" in url
    served = await client.get(url.split("?")[0])
    assert served.status_code == 200
    img = Image.open(io.BytesIO(served.content))
    assert img.format == "WEBP" and max(img.size) == 512  # resized
    assert not img.getexif() and b"SecretCamera" not in served.content  # metadata stripped
    assert (await client.get("/api/v1/u/pic")).json()["photo_url"] == url


async def test_photo_upload_rejects_non_images_and_oversize(client):
    u = await make_user()
    r = await client.put(
        "/api/v1/me/photo",
        headers=auth(u),
        files={"file": ("a.jpg", b"not an image at all", "image/jpeg")},
    )
    assert r.status_code == 415 and r.json()["code"] == "bad_image_type"
    r = await client.put(
        "/api/v1/me/photo",
        headers=auth(u),
        files={"file": ("a.png", b"\x89PNG" + b"0" * (5 * 1024 * 1024), "image/png")},
    )
    assert r.status_code == 413 and r.json()["code"] == "image_too_large"
    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, "GIF")
    r = await client.put(
        "/api/v1/me/photo", headers=auth(u), files={"file": ("a.gif", gif.getvalue(), "image/gif")}
    )
    assert r.status_code == 415  # allowed types are judged by content: GIF is not on the list


async def test_a_blank_name_is_refused_and_a_name_is_trimmed(client):
    """Regression: a name of spaces broke every place that shows a first name."""
    u = await make_user()
    r = await client.patch("/api/v1/me", headers=auth(u), json={"full_name": "   "})
    assert r.status_code == 422
    r = await client.patch("/api/v1/me", headers=auth(u), json={"full_name": "  Asha Rao "})
    assert r.status_code == 200 and r.json()["full_name"] == "Asha Rao"
