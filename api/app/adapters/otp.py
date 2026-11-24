import logging
from typing import Protocol

from app.core.config import get_settings

log = logging.getLogger("otp")


class OtpSender(Protocol):
    async def send(self, phone: str, code: str) -> None: ...


class ConsoleSender:
    """Dev only: prints the code in the server log instead of sending an SMS."""

    async def send(self, phone: str, code: str) -> None:
        log.warning("OTP for %s is %s", phone, code)


def get_otp_sender() -> OtpSender:
    if get_settings().environment != "dev":
        raise RuntimeError("No SMS provider configured. Add one in adapters/otp.py.")
    return ConsoleSender()
