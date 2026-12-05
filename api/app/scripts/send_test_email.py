"""Send one real email with the SMTP settings from your env file, to check they work.

    python -m app.scripts.send_test_email you@gmail.com

Prints what was used (never the password) and either "sent" or why it failed, in plain words.
"""

import asyncio
import smtplib
import socket
import ssl
import sys

from app.adapters.email import SmtpEmailSender
from app.core.config import get_settings


def explain(exc: Exception) -> str:
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return (
            "The server refused the login. For Gmail: turn on 2-Step Verification and use a "
            "16-letter App Password (not your usual password); SMTP_USER is the Gmail address."
        )
    if isinstance(exc, smtplib.SMTPSenderRefused | smtplib.SMTPRecipientsRefused):
        return (
            "The server refused the sender or the recipient. EMAIL_FROM must be your Gmail address."
        )
    if isinstance(exc, socket.gaierror | TimeoutError | ConnectionRefusedError):
        return (
            "Could not reach the server. Check SMTP_HOST and SMTP_PORT, and that port 587 is open."
        )
    if isinstance(exc, ssl.SSLError):
        return (
            "The secure connection failed. Port 587 needs SMTP_TLS=true; 465 is already encrypted."
        )
    return f"{type(exc).__name__}: {exc}"


async def main(to: str) -> int:
    s = get_settings()
    if not s.smtp_host:
        print("SMTP_HOST is not set, so no real email can be sent. See docs/GMAIL-SMTP.md.")
        return 2
    print(
        f"Using {s.smtp_host}:{s.smtp_port}, login {s.smtp_user or '(none)'}, from {s.email_from}"
    )
    sender = SmtpEmailSender(
        s.smtp_host, s.smtp_port, s.smtp_user, s.smtp_password, s.smtp_tls, s.email_from
    )
    try:
        await sender.send(
            to,
            "Project Party test email",
            "If you can read this, Project Party can send email.",
            "<p>If you can read this, <b>Project Party</b> can send email.</p>",
        )
    except Exception as exc:  # noqa: BLE001 - we want every kind of failure explained
        print("FAILED:", explain(exc))
        return 1
    print(f"sent to {to}. Check the inbox (and the spam folder the first time).")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -m app.scripts.send_test_email you@gmail.com")
        sys.exit(2)
    sys.exit(asyncio.run(main(sys.argv[1])))
