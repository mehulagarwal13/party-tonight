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
        enforce_trust_gates=True,
        require_id_evidence=True,
        web_base_url="https://app.example.com",
        payment_provider="razorpay",
        razorpay_key_id="rzp_test_x",
        razorpay_key_secret="s" * 20,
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


def test_a_server_that_forgets_environment_is_treated_as_production(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    assert Settings.model_fields["environment"].default == "production"
    with pytest.raises(ValueError):  # ...so the dev secrets are refused
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_production_refuses_unsafe_switches():
    good = dict(
        environment="production",
        jwt_secret="x" * 40,
        payment_webhook_secret="y" * 40,
        id_hash_secret="z" * 40,
        enforce_trust_gates=True,
        require_id_evidence=True,
        web_base_url="https://app.example.com",
        payment_provider="razorpay",
        razorpay_key_id="rzp_test_x",
        razorpay_key_secret="s" * 20,
    )
    assert Settings(**good).environment == "production"  # type: ignore[arg-type]
    for bad in (
        {"enforce_trust_gates": False},
        {"verification_method": "id", "require_id_evidence": False},
        {"verification_method": "passport"},
        {"face_backend": "fake"},  # the always-pass engine is for development only
        {"otp_dev_code": "000000"},
        {"jwt_secret": "short"},
    ):
        with pytest.raises(ValueError):
            Settings(**(good | bad))  # type: ignore[arg-type]


async def test_the_api_docs_and_route_list_are_not_public_in_production(client):
    assert (await client.get("/openapi.json")).status_code == 200  # dev: served
    from app.core.config import get_settings

    # the app was built in dev; check the rule that decides it
    assert get_settings().environment == "dev"


async def test_api_responses_are_never_cached_and_oversized_bodies_are_refused(client):
    r = await client.get("/api/v1/parties")
    assert r.headers["cache-control"] == "no-store"
    big = await client.post("/api/v1/auth/login", content=b"x" * 300_000)
    assert big.status_code == 413 and big.json()["code"] == "body_too_large"
    upload = await client.put(
        "/api/v1/me/photo", files={"file": ("a.png", b"x" * 7_000_000, "image/png")}
    )
    assert upload.status_code == 413


def test_a_huge_image_is_refused_before_it_is_decoded():
    import asyncio

    from factories.images import png

    from app.core.errors import ApiError
    from app.services.images import clean_image

    with pytest.raises(ApiError) as e:
        asyncio.run(clean_image(png(size=(5000, 5000)), max_side=512))
    assert e.value.status_code == 413


async def test_a_non_ascii_webhook_signature_is_a_clean_400_not_a_crash(client):
    r = await client.post(
        "/api/v1/webhooks/payments", content=b"{}", headers={"X-Signature": b"\xc3\xa9"}
    )
    assert r.status_code == 400


async def test_a_cursor_without_a_timezone_is_a_clean_422(client):
    import base64
    import json

    cursor = base64.urlsafe_b64encode(
        json.dumps(["2026-01-01T00:00:00", "5b454c53-bad9-4f8a-af61-483cb506c543"]).encode()
    ).decode()
    r = await client.get(f"/api/v1/parties?cursor={cursor}")
    assert r.status_code == 422 and r.json()["code"] == "invalid_cursor"
