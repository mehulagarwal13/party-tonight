import asyncio
import json
import logging
from typing import Any, Protocol

from pywebpush import WebPushException, webpush

from app.core.config import get_settings

log = logging.getLogger("push")


class PushGone(Exception):
    """The browser says this subscription no longer exists (uninstalled, permission revoked)."""


class PushSender(Protocol):
    async def send(self, subscription: dict[str, Any], payload: dict[str, str]) -> None: ...


class WebPushSender:
    """Sends through the browser's own push service, signed with our VAPID key."""

    def __init__(self, private_key: str, subject: str) -> None:
        self._key, self._subject = private_key, subject

    def _send(self, subscription: dict[str, Any], payload: dict[str, str]) -> None:
        try:
            webpush(
                subscription_info=subscription,
                data=json.dumps(payload),
                vapid_private_key=self._key,
                vapid_claims={"sub": self._subject},
                ttl=3600,  # an alert that old is no use
                timeout=15,
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                raise PushGone from exc
            raise

    async def send(self, subscription: dict[str, Any], payload: dict[str, str]) -> None:
        await asyncio.to_thread(self._send, subscription, payload)


def push_enabled() -> bool:
    s = get_settings()
    return bool(s.vapid_public_key and s.vapid_private_key)


def get_push_sender() -> PushSender:
    s = get_settings()
    assert s.vapid_private_key
    return WebPushSender(s.vapid_private_key, s.vapid_subject)
