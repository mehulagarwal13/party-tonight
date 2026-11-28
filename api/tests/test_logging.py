import io
import json
import logging

from app.core.logging import JsonFormatter


async def test_every_request_is_logged_once_as_json_with_its_request_id_and_no_secrets(client):
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("access")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        r = await client.get(
            "/api/v1/parties?cursor=SECRET-TOKEN", headers={"X-Request-ID": "trace-123"}
        )
        await client.get("/health")  # health checks are not logged
    finally:
        logger.removeHandler(handler)
    lines = [json.loads(x) for x in stream.getvalue().splitlines()]
    assert len(lines) == 1
    line = lines[0]
    assert (
        line["method"] == "GET"
        and line["path"] == "/api/v1/parties"
        and line["status"] == r.status_code
    )
    assert line["request_id"] == "trace-123" and line["ms"] >= 0
    assert "SECRET" not in stream.getvalue()


async def test_an_oversized_request_id_is_cut_not_trusted(client):
    r = await client.get("/health", headers={"X-Request-ID": "x" * 500})
    assert len(r.headers["x-request-id"]) == 64


def test_exceptions_become_one_json_line():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    log = logging.getLogger("unit")
    log.addHandler(handler)
    try:
        try:
            raise ValueError("boom")
        except ValueError:
            log.exception("it failed", extra={"party": "p1"})
    finally:
        log.removeHandler(handler)
    out = json.loads(stream.getvalue())
    assert (
        out["level"] == "ERROR" and out["party"] == "p1" and "ValueError: boom" in out["exception"]
    )
