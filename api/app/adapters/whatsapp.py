"""Sending WhatsApp messages. Businesses may only start a conversation with a template WhatsApp
approved beforehand, so every message is a template name plus its {{1}}, {{2}}... values."""

import logging
from typing import Protocol

import httpx

from app.core.config import get_settings

log = logging.getLogger("whatsapp")
GRAPH = "https://graph.facebook.com/v21.0"


class WhatsAppError(Exception):
    """The message did not go. `retry`: worth trying again later (network, rate limit, 5xx)."""

    def __init__(self, message: str, *, retry: bool) -> None:
        super().__init__(message)
        self.retry = retry


class WhatsAppSender(Protocol):
    async def send(self, to: str, template: str, params: list[str]) -> None: ...


class MetaWhatsApp:
    """Meta's WhatsApp Cloud API."""

    def __init__(self, token: str, phone_number_id: str, language: str) -> None:
        self._url = f"{GRAPH}/{phone_number_id}/messages"
        self._headers = {"Authorization": f"Bearer {token}"}
        self._language = language

    async def send(self, to: str, template: str, params: list[str]) -> None:
        body = {
            "messaging_product": "whatsapp",
            "to": to.lstrip("+"),
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": self._language},
                "components": [
                    {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
                ],
            },
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(self._url, json=body, headers=self._headers)
        except httpx.HTTPError as exc:
            raise WhatsAppError(
                f"WhatsApp could not be reached: {type(exc).__name__}", retry=True
            ) from exc
        if r.status_code >= 400:
            try:
                why = str(r.json().get("error", {}).get("message", ""))
            except ValueError:
                why = ""
            retry = r.status_code == 429 or r.status_code >= 500
            raise WhatsAppError(f"WhatsApp said {r.status_code}: {why}"[:200], retry=retry)


class FakeWhatsApp:
    """Development: writes the message to the log and keeps it, so tests can look."""

    sent: list[tuple[str, str, list[str]]] = []

    async def send(self, to: str, template: str, params: list[str]) -> None:
        log.info("whatsapp (fake) to %s: %s %s", to, template, params)
        self.sent.append((to, template, params))


def whatsapp_enabled() -> bool:
    return get_settings().whatsapp_backend in ("fake", "meta")


def get_whatsapp_sender() -> WhatsAppSender:
    s = get_settings()
    if s.whatsapp_backend == "meta":
        assert s.whatsapp_token and s.whatsapp_phone_number_id
        return MetaWhatsApp(s.whatsapp_token, s.whatsapp_phone_number_id, s.whatsapp_language)
    return FakeWhatsApp()
