"""Optional error reporting. Nothing happens unless SENTRY_DSN is set.

When it is, crashes are sent with the stack trace and the request id, but never personal data: no
request bodies, cookies, headers, query strings or user details (people's names, emails, phone
numbers and photos must not end up in a third party's error log).
"""

import logging
from typing import Any

from app.core.config import get_settings

log = logging.getLogger("monitoring")

_DROP = ("data", "cookies", "headers", "query_string", "env")


def scrub(event: dict[str, Any], _hint: object = None) -> dict[str, Any] | None:
    """Remove everything about the request except where it went, and who made it."""
    request = event.get("request")
    if isinstance(request, dict):
        for key in _DROP:
            request.pop(key, None)
        url = request.get("url")
        if isinstance(url, str):
            request["url"] = url.split("?", 1)[0]
    event.pop("user", None)
    extra = event.get("extra")
    if isinstance(extra, dict):
        extra.pop("sys.argv", None)
    return event


def init_monitoring() -> bool:
    """Start error reporting if it is configured. Returns whether it is on."""
    s = get_settings()
    if not s.sentry_dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        log.warning("SENTRY_DSN is set but sentry-sdk is not installed: pip install sentry-sdk")
        return False
    sentry_sdk.init(
        dsn=s.sentry_dsn,
        environment=s.environment,
        send_default_pii=False,
        traces_sample_rate=s.sentry_traces_rate,
        before_send=scrub,  # type: ignore[arg-type]
    )
    log.info("error reporting is on")
    return True
