from datetime import UTC, datetime, timedelta

from factories.users import PASSWORD, make_user
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.profile import Profile
from app.models.user import RefreshToken, User

REG = {
    "email": "Asha@Example.com",
    "password": "s3cret-pass",
    "username": "Asha_K",
    "full_name": "Asha Kapoor",
    "dob": "1999-04-02",
    "accepted_terms": True,
}


async def register(client, **over):
    return await client.post("/api/v1/auth/register", json={**REG, **over})


async def test_register_creates_user_profile_and_logs_in(client):
    r = await register(client)
    assert r.status_code == 201
    body = r.json()
    assert (
        body["token_type"] == "bearer" and body["expires_in"] == get_settings().access_ttl_min * 60
    )
    async with SessionLocal() as s:
        user = (await s.execute(select(User))).scalar_one()
        profile = (await s.execute(select(Profile))).scalar_one()
    assert user.email == "asha@example.com" and user.password_hash != REG["password"]
    assert profile.username == "asha_k" and str(profile.dob) == "1999-04-02"
    # the access token works right away
    h = {"Authorization": f"Bearer {body['access_token']}"}
    assert (await client.get("/api/v1/ping", headers=h)).status_code == 200


async def test_register_rejects_under_18(client, freeze_time):
    freeze_time(datetime(2026, 5, 1, tzinfo=UTC))
    r = await register(client, dob="2008-05-02")  # turns 18 tomorrow
    assert r.status_code == 422 and r.json()["code"] == "underage" and "dob" in r.json()["fields"]
    assert (await register(client, dob="2008-05-01")).status_code == 201  # exactly 18 today


async def test_register_validation_lists_fields(client):
    r = await register(client, password="short", username="a b", email="nope")
    assert r.status_code == 422
    assert {"password", "username", "email"} <= set(r.json()["fields"])


async def test_duplicate_email_and_username(client):
    assert (await register(client)).status_code == 201
    r = await register(client, username="other_name", email="ASHA@example.com")
    assert r.status_code == 409 and r.json()["code"] == "email_taken"
    r = await register(client, email="new@example.com")
    assert r.status_code == 409 and r.json()["code"] == "username_taken"
    async with SessionLocal() as s:  # failed attempts left nothing behind
        assert (await s.execute(select(func.count()).select_from(User))).scalar_one() == 1


async def test_login_ok_and_generic_failure(client):
    u = await make_user(email="a@example.com")
    ok = await client.post(
        "/api/v1/auth/login", json={"email": "A@example.com", "password": PASSWORD}
    )
    assert ok.status_code == 200 and ok.json()["access_token"]
    wrong = await client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": "nope"}
    )
    unknown = await client.post(
        "/api/v1/auth/login", json={"email": "z@example.com", "password": PASSWORD}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["message"] == unknown.json()["message"]  # no account enumeration
    assert u


async def test_suspended_user_cannot_login(client):
    from app.models.enums import ProfileStatus

    await make_user(email="s@example.com", status=ProfileStatus.suspended)
    r = await client.post(
        "/api/v1/auth/login", json={"email": "s@example.com", "password": PASSWORD}
    )
    assert r.status_code == 403 and r.json()["code"] == "suspended"


async def test_login_is_rate_limited_per_email(client):
    await make_user(email="r@example.com")
    for _ in range(8):
        await client.post("/api/v1/auth/login", json={"email": "r@example.com", "password": "bad"})
    r = await client.post(
        "/api/v1/auth/login", json={"email": "r@example.com", "password": PASSWORD}
    )
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"


async def test_refresh_rotates_and_reuse_kills_the_family(client):
    first = (await register(client)).json()
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert r2.status_code == 200
    second = r2.json()
    assert second["refresh_token"] != first["refresh_token"]
    # replaying the OLD token is theft: rejected, and the new token dies with it
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    ).status_code == 401
    after = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )
    assert after.status_code == 401 and after.json()["code"] == "invalid_token"


async def test_refresh_unknown_and_expired(client, freeze_time):
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40})
    ).status_code == 401
    t0 = datetime(2026, 5, 1, tzinfo=UTC)
    freeze_time(t0)
    tok = (await register(client, dob="1990-01-01")).json()["refresh_token"]
    freeze_time(t0 + timedelta(days=get_settings().refresh_ttl_days, seconds=1))
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    ).status_code == 401


async def test_logout_revokes_the_login(client):
    tok = (await register(client)).json()["refresh_token"]
    assert (
        await client.post("/api/v1/auth/logout", json={"refresh_token": tok})
    ).status_code == 204
    assert (
        await client.post("/api/v1/auth/logout", json={"refresh_token": tok})
    ).status_code == 204  # idempotent
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
    ).status_code == 401
    async with SessionLocal() as s:
        assert (
            await s.execute(select(RefreshToken).where(RefreshToken.revoked_at.is_(None)))
        ).first() is None


async def test_refresh_tokens_are_stored_hashed(client):
    tok = (await register(client)).json()["refresh_token"]
    async with SessionLocal() as s:
        stored = (await s.execute(select(RefreshToken.token_hash))).scalar_one()
    assert stored != tok and len(stored) == 64


async def test_parallel_refresh_with_one_token_succeeds_once(client):
    import asyncio

    tok = (await register(client)).json()["refresh_token"]
    rs = await asyncio.gather(
        *[client.post("/api/v1/auth/refresh", json={"refresh_token": tok}) for _ in range(5)]
    )
    assert sorted(r.status_code for r in rs).count(200) == 1


async def test_terms_must_be_accepted_and_the_time_is_recorded(client):
    r = await register(client, accepted_terms=False)
    assert r.status_code == 422 and "accepted_terms" in r.json()["fields"]
    r = await client.post(
        "/api/v1/auth/register", json={k: v for k, v in REG.items() if k != "accepted_terms"}
    )
    assert r.status_code == 422
    assert (await register(client)).status_code == 201
    async with SessionLocal() as s:
        assert (await s.scalars(select(User.terms_accepted_at))).one() is not None
