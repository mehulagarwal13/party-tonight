import time
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI

from app.core import security
from app.core.errors import install_error_handlers
from app.core.security import CurrentUser, get_current_user, require_role

ISS = "https://test.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())

app = FastAPI()
install_error_handlers(app)


@app.get("/me")
async def me(user: CurrentUser = Depends(get_current_user)):
    return {"id": user.id}


@app.get("/admin", dependencies=[Depends(require_role("admin"))])
async def admin():
    return {"ok": True}


def token(key=KEY, **over):
    claims = {"sub": "u1", "aud": "authenticated", "iss": ISS, "exp": int(time.time()) + 60}
    claims.update(over)
    return jwt.encode(claims, key, algorithm="ES256", headers={"kid": "k1"})


@pytest.fixture(autouse=True)
def fake_jwks(monkeypatch):
    client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=KEY.public_key())
    )
    monkeypatch.setattr(security, "_jwks", lambda: client)


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c


async def get(client, path, tok=None):
    return await client.get(path, headers={"Authorization": f"Bearer {tok}"} if tok else {})


async def test_valid_token(client):
    r = await get(client, "/me", token())
    assert r.status_code == 200 and r.json() == {"id": "u1"}


async def test_missing_token(client):
    r = await get(client, "/me")
    assert r.status_code == 401 and r.json()["code"] == "not_authenticated"


@pytest.mark.parametrize(
    "tok,code",
    [
        (lambda: token(exp=int(time.time()) - 10), "token_expired"),
        (lambda: token(key=OTHER_KEY), "invalid_token"),
        (lambda: token(aud="other"), "invalid_token"),
        (lambda: token(iss="https://evil.example/auth/v1"), "invalid_token"),
        (lambda: "not-a-jwt", "invalid_token"),
    ],
)
async def test_bad_tokens_are_401(client, tok, code):
    r = await get(client, "/me", tok())
    assert r.status_code == 401 and r.json()["code"] == code


async def test_jwks_down_is_503(client, monkeypatch):
    def boom(_t):
        raise jwt.PyJWKClientConnectionError("down")

    monkeypatch.setattr(security, "_jwks", lambda: SimpleNamespace(get_signing_key_from_jwt=boom))
    r = await get(client, "/me", token())
    assert r.status_code == 503 and r.json()["code"] == "auth_unavailable"


async def test_admin_role(client):
    assert (await get(client, "/admin", token())).status_code == 403
    admin = token(app_metadata={"role": "admin"})
    assert (await get(client, "/admin", admin)).status_code == 200


async def test_require_verified_stub_passes_signed_in_user(client):
    from app.services.verification import require_verified

    app.add_api_route("/v", lambda user=Depends(require_verified): {"id": user.id})
    r = await get(client, "/v", token())
    assert r.status_code == 200 and r.json() == {"id": "u1"}
