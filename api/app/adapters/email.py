import logging
from typing import Protocol

from app.core.config import get_settings

log = logging.getLogger("email")


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    """Dev only: prints the email in the server log instead of sending it."""

    async def send(self, to: str, subject: str, body: str) -> None:
        log.warning("EMAIL to %s | %s | %s", to, subject, body)


class NoProvider:
    """Outside dev until a real provider is added in this file: nothing is sent, and the message
    is never logged (it holds a secret link)."""

    async def send(self, to: str, subject: str, body: str) -> None:
        log.error("No email provider configured; dropped %r for a user.", subject)


def get_email_sender() -> EmailSender:
    return ConsoleEmailSender() if get_settings().environment == "dev" else NoProvider()
