import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from factories.users import auth, make_user
from fastapi import Depends, FastAPI

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.security import (
    CurrentUser,
    create_access_token,
    get_current_user,
    hash_password,
    require_role,
    verify_password,
)
from app.models.enums import ProfileStatus, Role
from app.services.verification import require_verified

app = FastAPI()
install_error_handlers(app)


@app.get("/me")
async def me(user: CurrentUser = Depends(get_current_user)):
    return {"id": str(user.id), "role": user.role}


@app.get("/admin", dependencies=[Depends(require_role(Role.admin))])
async def admin():
    return {"ok": True}


@app.get("/v")
async def v(user: CurrentUser = Depends(require_verified)):
    return {"id": str(user.id)}


@pytest.fixture
async def c():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as x:
        yield x


def forged(**over):
    claims = {"sub": str(uuid.uuid4()), "typ": "access", "exp": int(time.time()) + 60}
    claims.update(over)
    return jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")


async def test_passwords_hash_and_verify():
    h = await hash_password("correct horse")
    assert h != "correct horse"
    assert await verify_password("correct horse", h)
    assert not await verify_password("wrong", h)
    assert not await verify_password("anything", None)  # unknown user is just "wrong"


async def test_valid_token_loads_user_from_db(c):
    u = await make_user()
    r = await c.get("/me", headers=auth(u))
    assert r.status_code == 200 and r.json() == {"id": str(u.id), "role": "user"}


async def test_missing_token(c):
    r = await c.get("/me")
    assert r.status_code == 401 and r.json()["code"] == "not_authenticated"


@pytest.mark.parametrize(
    "tok,code",
    [
        (lambda: forged(exp=int(time.time()) - 10), "token_expired"),
        (
            lambda: jwt.encode(
                {"sub": "x", "exp": int(time.time()) + 60},
                "another-signing-key-0123456789-abcdef",
                "HS256",
            ),
            "invalid_token",
        ),
        (lambda: forged(typ="refresh"), "invalid_token"),
        (lambda: forged(sub="not-a-uuid"), "invalid_token"),
        (lambda: forged(sub=str(uuid.uuid4())), "invalid_token"),  # user does not exist
        (lambda: "not-a-jwt", "invalid_token"),
    ],
)
async def test_bad_tokens_are_401(c, tok, code):
    r = await c.get("/me", headers={"Authorization": f"Bearer {tok()}"})
    assert r.status_code == 401 and r.json()["code"] == code


async def test_alg_none_token_is_rejected(c):
    u = await make_user()
    t = jwt.encode(
        {"sub": str(u.id), "typ": "access", "exp": int(time.time()) + 60}, None, algorithm="none"
    )
    assert (await c.get("/me", headers={"Authorization": f"Bearer {t}"})).status_code == 401


async def test_token_expires_with_the_clock(c, freeze_time):
    u = await make_user()
    t0 = datetime(2026, 5, 1, tzinfo=UTC)
    ttl = timedelta(minutes=get_settings().access_ttl_min)
    freeze_time(t0)
    h = auth(u)
    freeze_time(t0 + ttl - timedelta(seconds=1))
    assert (await c.get("/me", headers=h)).status_code == 200
    freeze_time(t0 + ttl + timedelta(seconds=1))
    r = await c.get("/me", headers=h)
    assert r.status_code == 401 and r.json()["code"] == "token_expired"


async def test_suspended_user_is_blocked_immediately(c):
    u = await make_user(status=ProfileStatus.suspended)
    r = await c.get("/me", headers=auth(u))
    assert r.status_code == 403 and r.json()["code"] == "suspended"


async def test_admin_role_comes_from_db_not_token(c):
    u = await make_user()
    assert (await c.get("/admin", headers=auth(u))).status_code == 403
    a = await make_user(role=Role.admin)
    assert (await c.get("/admin", headers=auth(a))).status_code == 200


async def test_require_verified_stub_passes_signed_in_user(c):
    u = await make_user()
    assert (await c.get("/v", headers=auth(u))).status_code == 200
    assert create_access_token(u.id)


async def test_public_pages_answer_an_expired_token_with_401_so_the_app_refreshes(
    client, freeze_time
):
    """Regression: an expired token was read as "anonymous", so blocked hosts came back."""
    u = await make_user()
    t0 = datetime(2026, 5, 1, tzinfo=UTC)
    freeze_time(t0)
    h = auth(u)
    assert (await client.get("/api/v1/parties", headers=h)).status_code == 200
    freeze_time(t0 + timedelta(minutes=get_settings().access_ttl_min, seconds=1))
    r = await client.get("/api/v1/parties", headers=h)
    assert r.status_code == 401 and r.json()["code"] == "token_expired"
    bad = {"Authorization": "Bearer nonsense"}
    assert (await client.get("/api/v1/parties", headers=bad)).status_code == 200  # still anonymous
    assert (await client.get("/api/v1/parties")).status_code == 200
