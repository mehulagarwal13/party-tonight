import sys
import types

from app.core import monitoring
from app.core.config import get_settings


def test_nothing_happens_without_a_dsn(monkeypatch):
    monkeypatch.setattr(get_settings(), "sentry_dsn", None)
    assert monitoring.init_monitoring() is False


def test_with_a_dsn_it_starts_with_personal_data_off_and_the_scrubber_attached(monkeypatch):
    calls = {}
    fake = types.SimpleNamespace(init=lambda **kw: calls.update(kw))
    monkeypatch.setitem(sys.modules, "sentry_sdk", fake)
    monkeypatch.setattr(get_settings(), "sentry_dsn", "https://key@example.ingest.sentry.io/1")
    assert monitoring.init_monitoring() is True
    assert calls["send_default_pii"] is False and calls["before_send"] is monitoring.scrub
    assert calls["traces_sample_rate"] == 0.0 and calls["environment"] == "dev"


def test_a_missing_sdk_is_a_warning_not_a_crash(monkeypatch):
    monkeypatch.setitem(sys.modules, "sentry_sdk", None)  # makes `import sentry_sdk` fail
    monkeypatch.setattr(get_settings(), "sentry_dsn", "https://key@example.ingest.sentry.io/1")
    assert monitoring.init_monitoring() is False


def test_the_scrubber_removes_everything_personal_from_a_report():
    event = {
        "message": "boom",
        "request": {
            "url": "https://app.example.com/api/v1/auth/login?email=a@b.com",
            "method": "POST",
            "data": {"email": "a@b.com", "password": "secret"},
            "cookies": {"s": "1"},
            "headers": {"Authorization": "Bearer abc"},
            "query_string": "email=a@b.com",
        },
        "user": {"id": "u1", "email": "a@b.com", "ip_address": "1.2.3.4"},
    }
    out = monitoring.scrub(event)
    assert out["request"] == {"url": "https://app.example.com/api/v1/auth/login", "method": "POST"}
    assert "user" not in out and out["message"] == "boom"
    assert "secret" not in str(out) and "a@b.com" not in str(out) and "Bearer" not in str(out)
