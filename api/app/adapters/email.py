import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Protocol

from app.core.config import get_settings

log = logging.getLogger("email")


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None: ...


class ConsoleEmailSender:
    """Dev only: prints the email in the server log instead of sending it."""

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        log.warning("EMAIL to %s | %s | %s", to, subject, text)


class SmtpEmailSender:
    """Real delivery through any SMTP server. The blocking socket work runs in a thread."""

    def __init__(
        self, host: str, port: int, user: str | None, password: str | None, tls: bool, sender: str
    ) -> None:
        self.host, self.port, self.user, self.password, self.tls, self.sender = (
            host,
            port,
            user,
            password,
            tls,
            sender,
        )

    def _send(self, message: EmailMessage) -> None:
        context = ssl.create_default_context()
        if self.port == 465:  # "SMTPS": encrypted from the first byte (Gmail also offers this)
            with smtplib.SMTP_SSL(self.host, self.port, timeout=20, context=context) as server:
                self._deliver(server, message)
            return
        with smtplib.SMTP(self.host, self.port, timeout=20) as server:
            if self.tls:  # port 587: start plain, then switch to TLS before logging in
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
            self._deliver(server, message)

    def _deliver(self, server: smtplib.SMTP, message: EmailMessage) -> None:
        if self.user and self.password:
            server.login(self.user, self.password)
        server.send_message(message)

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self.sender, to, subject
        message["Date"] = formatdate(
            localtime=False
        )  # some servers score mail without these as spam
        message["Message-ID"] = make_msgid(
            domain=self.sender.rsplit("@", 1)[-1].strip("> ") or None
        )
        message.set_content(text)
        if html:
            message.add_alternative(html, subtype="html")
        await asyncio.to_thread(self._send, message)


class NoProvider:
    """Outside dev with no SMTP_HOST: nothing can be sent. Failing makes the outbox keep the mail
    and retry, so it goes out once a provider is configured (the message is never logged)."""

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        raise RuntimeError("No email provider configured: set SMTP_HOST.")


def get_email_sender() -> EmailSender:
    s = get_settings()
    if s.smtp_host:
        return SmtpEmailSender(
            s.smtp_host, s.smtp_port, s.smtp_user, s.smtp_password, s.smtp_tls, s.email_from
        )
    return ConsoleEmailSender() if s.environment == "dev" else NoProvider()
