import httpx
import pytest

from app.core.db import get_session
from app.main import app


class OkSession:
    async def execute(self, *_):
        return None


class DownSession:
    async def execute(self, *_):
        raise ConnectionError("db down")


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()


async def test_health_and_generated_request_id(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert len(r.headers["x-request-id"]) == 32


async def test_request_id_is_echoed(client):
    r = await client.get("/health", headers={"X-Request-ID": "abc"})
    assert r.headers["x-request-id"] == "abc"


async def test_unknown_route_uses_error_shape(client):
    r = await client.get("/nope", headers={"X-Request-ID": "abc"})
    assert r.status_code == 404
    assert r.json() == {"code": "http_error", "message": "Not Found", "request_id": "abc"}


async def test_ready_ok(client):
    app.dependency_overrides[get_session] = lambda: OkSession()
    assert (await client.get("/ready")).json() == {"status": "ready"}


async def test_ready_503_when_db_down(client):
    app.dependency_overrides[get_session] = lambda: DownSession()
    r = await client.get("/ready")
    assert r.status_code == 503 and r.json()["code"] == "db_unavailable"


async def test_unhandled_error_hides_internals():
    @app.get("/_boom")
    async def boom():
        raise RuntimeError("secret detail")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/_boom")
    assert r.status_code == 500
    assert r.json()["code"] == "internal_error" and "secret" not in r.text


async def test_routers_are_auto_mounted_under_api_v1(client):
    # app/routers/ping.py defines `router`; no edit to main.py was needed to mount it.
    r = await client.get("/api/v1/ping")
    assert r.status_code == 200 and r.json() == {"pong": True}


async def test_validation_errors_list_every_field(client):
    from fastapi import Query

    @app.get("/_v")
    async def v(a: int = Query(), b: int = Query()):
        return {}

    r = await client.get("/_v")
    body = r.json()
    assert r.status_code == 422 and body["code"] == "validation_error"
    assert set(body["fields"]) == {"query.a", "query.b"}
