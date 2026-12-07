"""Email: written to an outbox in the caller's transaction, sent by a worker with retries.

Only people who confirmed their email address (and did not switch emails off) get booking and
payout emails. Verification and password-reset emails always go, since they are the point.
"""

import hashlib
import html
import logging
import secrets
import uuid
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.email import get_email_sender
from app.core import clock
from app.core.config import get_settings
from app.core.db import transaction
from app.core.errors import ApiError
from app.models.email import EmailOutbox, EmailVerification
from app.models.enums import EmailStatus, NotificationKind
from app.models.user import User

log = logging.getLogger("mailer")

MAX_ATTEMPTS = 6
LEASE = timedelta(minutes=5)  # a claimed email is not touched by another worker for this long
VERIFY_TTL = timedelta(hours=24)

# Notifications that are also worth an email (the rest stay in the app).
EMAIL_KINDS = {
    NotificationKind.superhost_earned,
    NotificationKind.season_prize,
    NotificationKind.booking_confirmed,
    NotificationKind.request_approved,
    NotificationKind.request_rejected,
    NotificationKind.booking_cancelled,
    NotificationKind.party_reminder,
    NotificationKind.waitlist_offer,
    NotificationKind.payout_paid,
    NotificationKind.new_message,
    NotificationKind.listing_approved,
    NotificationKind.listing_rejected,
}


def render_email(
    heading: str, paragraphs: list[str], button: tuple[str, str] | None = None
) -> tuple[str, str]:
    """(plain text, html) for one message: a heading, a few paragraphs, an optional button."""
    text = "\n\n".join([heading, *paragraphs] + ([f"{button[0]}: {button[1]}"] if button else []))
    text += "\n\n-- Project Party. You can switch these emails off in your profile."
    paragraph = '<p style="margin:0 0 14px;font-size:16px;line-height:1.5">{}</p>'
    body = "".join(paragraph.format(html.escape(p)) for p in paragraphs)
    cta = ""
    if button:
        cta = (
            f'<p style="margin:22px 0"><a href="{html.escape(button[1])}" style="background:#111;color:#f4eee3;'
            f'padding:13px 22px;border-radius:14px;text-decoration:none;font-weight:600">{html.escape(button[0])}</a></p>'
        )
    small = "font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:#5e574c"
    page = (
        '<div style="background:#f4eee3;padding:28px 12px;font-family:Inter,Arial,sans-serif;color:#111">'
        '<div style="max-width:520px;margin:auto;background:#fbf8f2;border-radius:24px;padding:28px">'
        f'<p style="margin:0 0 6px;{small}">Project Party</p>'
        '<h1 style="margin:0 0 16px;font-family:Georgia,serif;font-size:26px;line-height:1.2">'
        f"{html.escape(heading)}</h1>{body}{cta}"
        '<p style="margin:22px 0 0;font-size:12px;color:#5e574c">'
        "You can switch these emails off in your profile.</p></div></div>"
    )
    return text, page


async def queue_email(
    session: AsyncSession,
    *,
    to: str,
    subject: str,
    heading: str,
    paragraphs: list[str],
    button: tuple[str, str] | None = None,
    user_id: uuid.UUID | None = None,
) -> EmailOutbox:
    text, page = render_email(heading, paragraphs, button)
    row = EmailOutbox(
        user_id=user_id, to_email=to, subject=subject[:200], text_body=text, html_body=page,
        next_attempt_at=clock.utcnow(),
    )  # fmt: skip
    session.add(row)
    await session.flush()
    return row


def link(path: str) -> str:
    return f"{get_settings().web_base_url.rstrip('/')}{path}"


def notification_link(kind: NotificationKind, data: dict[str, Any]) -> str:
    if isinstance(data.get("booking_id"), str):
        return link(f"/tickets/{data['booking_id']}")
    if kind in (NotificationKind.listing_approved, NotificationKind.listing_rejected):
        return link("/host")
    if kind in (
        NotificationKind.payout_paid,
        NotificationKind.superhost_earned,
        NotificationKind.superhost_lost,
    ):
        return link("/host")
    if kind == NotificationKind.season_prize:
        return link("/leaderboard")
    if kind == NotificationKind.new_message and isinstance(data.get("conversation_id"), str):
        return link(f"/messages/t/{data['conversation_id']}")
    return link("/tickets")


async def email_notification(
    session: AsyncSession, user_id: uuid.UUID, kind: NotificationKind, title: str, body: str,
    data: dict[str, Any],
) -> None:  # fmt: skip
    """Also email an in-app notification, if it is worth it and the person wants it."""
    if kind not in EMAIL_KINDS:
        return
    user = await session.get(User, user_id)
    if user is None or user.email_verified_at is None or not user.email_notifications:
        return
    await queue_email(
        session, to=user.email, subject=title, heading=title, paragraphs=[body],
        button=("Open Project Party", notification_link(kind, data)), user_id=user_id,
    )  # fmt: skip


# ---- sending (the worker) ----


def _backoff(attempts: int) -> timedelta:
    return min(timedelta(hours=6), timedelta(minutes=2 ** min(attempts, 9)))  # 2, 4, 8 ... minutes


async def deliver_due(limit: int = 25) -> dict[str, int]:
    """Send what is due. Network calls happen with no database transaction open, and every email
    is claimed with a lease first, so two workers never send the same one."""
    now = clock.utcnow()
    claimed: list[tuple[uuid.UUID, str, str, str, str | None]] = []
    async with transaction() as session:
        rows = (
            await session.scalars(
                select(EmailOutbox)
                .where(
                    EmailOutbox.status == EmailStatus.pending, EmailOutbox.next_attempt_at <= now
                )
                .order_by(EmailOutbox.next_attempt_at, EmailOutbox.id)
                .limit(limit)
            )
        ).all()
        for row in rows:
            won = await session.execute(
                update(EmailOutbox)
                .where(EmailOutbox.id == row.id, EmailOutbox.next_attempt_at == row.next_attempt_at)
                .values(next_attempt_at=now + LEASE)
            )
            if cast("CursorResult[Any]", won).rowcount:
                claimed.append((row.id, row.to_email, row.subject, row.text_body, row.html_body))
    sender = get_email_sender()
    sent = failed = 0
    for email_id, to, subject, text, page in claimed:
        error: str | None = None
        try:
            await sender.send(to, subject, text, page)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"[:300]
            log.warning("email %s failed: %s", email_id, type(exc).__name__)
        async with transaction() as session:
            mail = await session.get(EmailOutbox, email_id)
            assert mail is not None
            mail.attempts += 1
            if error is None:
                mail.status, mail.sent_at, mail.last_error = EmailStatus.sent, clock.utcnow(), None
                sent += 1
            else:
                mail.last_error = error
                if mail.attempts >= MAX_ATTEMPTS:
                    mail.status = EmailStatus.failed
                    log.error("email %s gave up after %s tries", email_id, mail.attempts)
                else:
                    mail.next_attempt_at = clock.utcnow() + _backoff(mail.attempts)
                failed += 1
    return {"sent": sent, "failed": failed}


# ---- confirming an email address ----


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def request_email_verification(session: AsyncSession, user_id: uuid.UUID) -> bool:
    """Send the confirmation link. Returns False if the address is already confirmed."""
    user = await session.get(User, user_id)
    assert user is not None
    if user.email_verified_at is not None:
        return False
    raw = secrets.token_urlsafe(32)
    session.add(
        EmailVerification(
            user_id=user_id, token_hash=_hash(raw), expires_at=clock.utcnow() + VERIFY_TTL
        )
    )
    await session.flush()
    await queue_email(
        session,
        to=user.email,
        subject="Confirm your email",
        heading="Confirm your email",
        paragraphs=["Tap the button to confirm this is your email. The link works for 24 hours."],
        button=("Confirm my email", link(f"/verify-email?token={raw}")),
        user_id=user_id,
    )
    return True


async def confirm_email(session: AsyncSession, token: str) -> None:
    now = clock.utcnow()
    bad = ApiError(400, "invalid_link", "This link is not valid any more. Ask for a new one.")
    row = await session.scalar(
        select(EmailVerification).where(EmailVerification.token_hash == _hash(token))
    )
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise bad
    claimed = await session.execute(
        update(EmailVerification)
        .where(EmailVerification.id == row.id, EmailVerification.used_at.is_(None))
        .values(used_at=now)
    )
    if cast("CursorResult[Any]", claimed).rowcount == 0:
        raise bad
    await session.execute(update(User).where(User.id == row.user_id).values(email_verified_at=now))
