import pytest
from factories.users import auth, make_user

from app.core.config import Settings


@pytest.mark.parametrize("path", ["/health", "/api/v1/vibes", "/api/v1/parties", "/nope"])
async def test_every_response_carries_the_security_headers(client, path):
    r = await client.get(path)
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=(self)" in r.headers["permissions-policy"]


async def test_error_responses_and_uploads_get_them_too(client):
    assert (await client.get("/api/v1/me")).headers["x-frame-options"] == "DENY"  # a 401
    u = await make_user()
    r = await client.put(
        "/api/v1/me/photo",
        headers=auth(u),
        files={"file": ("a.jpg", b"not an image", "image/jpeg")},
    )
    assert r.status_code == 415 and r.headers["x-content-type-options"] == "nosniff"


def test_production_refuses_to_start_with_the_development_secrets():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(environment="production")
    ok = Settings(
        environment="production",
        jwt_secret="x" * 40,
        payment_webhook_secret="y" * 40,
        id_hash_secret="z" * 40,
    )
    assert ok.environment == "production"


async def test_cors_only_allows_the_known_origins(client):
    allowed = await client.options(
        "/api/v1/parties",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    denied = await client.options(
        "/api/v1/parties",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in denied.headers
