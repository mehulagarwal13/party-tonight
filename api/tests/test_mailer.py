import asyncio
import re
from datetime import timedelta

import pytest
from factories.users import auth, make_user
from sqlalchemy import select

from app.adapters import email as email_adapter
from app.core import clock
from app.core.db import SessionLocal
from app.models.email import EmailOutbox
from app.models.enums import EmailStatus, NotificationKind
from app.models.user import User
from app.services import mailer
from app.services.notifications import send_notification

BASE = "/api/v1"


class Recorder:
    def __init__(self, fail_times: int = 0, delay: float = 0.0):
        self.sent: list[tuple[str, str]] = []
        self.fail_times, self.delay = fail_times, delay

    async def send(self, to, subject, text, html=None):
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("smtp down")
        self.sent.append((to, subject))


@pytest.fixture
def provider(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(mailer, "get_email_sender", lambda: rec)
    return rec


async def queue(**kw):
    async with SessionLocal() as s:
        row = await mailer.queue_email(
            s, to="a@example.com", subject="Hello", heading="Hello", paragraphs=["Body"], **kw
        )
        await s.commit()
        return row.id


async def rows():
    async with SessionLocal() as s:
        return list((await s.scalars(select(EmailOutbox).order_by(EmailOutbox.created_at))).all())


async def test_a_queued_email_is_sent_once_and_marked_sent(provider):
    await queue()
    assert await mailer.deliver_due() == {"sent": 1, "failed": 0}
    assert provider.sent == [("a@example.com", "Hello")]
    (row,) = await rows()
    assert row.status == EmailStatus.sent and row.sent_at is not None and row.attempts == 1
    assert await mailer.deliver_due() == {"sent": 0, "failed": 0}  # nothing is sent twice


async def test_the_email_has_a_text_and_an_html_part_and_escapes_html(provider):
    text, page = mailer.render_email(
        "Hi <b>", ["<script>x</script>"], ("Open", "https://app/x?a=1&b=2")
    )
    assert "<script>" not in page and "&lt;script&gt;" in page and "&amp;b=2" in page
    assert "Open: https://app/x?a=1&b=2" in text and "switch these emails off" in text


async def test_a_failing_provider_is_retried_with_backoff_then_succeeds(provider, freeze_time):
    from datetime import UTC, datetime

    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    freeze_time(now)
    provider.fail_times = 2
    await queue()
    assert (await mailer.deliver_due())["failed"] == 1
    (row,) = await rows()
    assert (
        row.status == EmailStatus.pending
        and row.attempts == 1
        and "smtp down" in (row.last_error or "")
    )
    assert await mailer.deliver_due() == {"sent": 0, "failed": 0}  # not yet: it waits
    freeze_time(now + timedelta(minutes=3))
    assert (await mailer.deliver_due())["failed"] == 1  # second failure
    freeze_time(now + timedelta(minutes=30))
    assert (await mailer.deliver_due())["sent"] == 1  # the provider is back
    assert (await rows())[0].status == EmailStatus.sent


async def test_an_email_that_never_goes_through_is_given_up_on(provider, freeze_time):
    from datetime import UTC, datetime

    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    provider.fail_times = 99
    freeze_time(
        now
    )  # queue it at the pinned time too, or a real date later than `now` skips attempts
    await queue()
    for i in range(mailer.MAX_ATTEMPTS):
        freeze_time(now + timedelta(days=i))
        await mailer.deliver_due()
    (row,) = await rows()
    assert row.status == EmailStatus.failed and row.attempts == mailer.MAX_ATTEMPTS


async def test_two_workers_never_send_the_same_email(monkeypatch):
    rec = Recorder(delay=0.2)
    monkeypatch.setattr(mailer, "get_email_sender", lambda: rec)
    for _ in range(3):
        await queue()
    await asyncio.gather(mailer.deliver_due(), mailer.deliver_due())
    assert len(rec.sent) == 3  # each once, not six


async def test_no_email_is_left_behind_by_a_rolled_back_change():
    async with SessionLocal() as s:
        await mailer.queue_email(s, to="a@example.com", subject="x", heading="x", paragraphs=["y"])
        await s.rollback()
    assert await rows() == []


# ---- who gets booking emails ----


async def set_email(user, *, verified=True, notify=True):
    async with SessionLocal() as s:
        row = await s.get(User, user.id)
        row.email_verified_at = clock.utcnow() if verified else None  # type: ignore[union-attr]
        row.email_notifications = notify  # type: ignore[union-attr]
        await s.commit()


async def notify(user, kind=NotificationKind.booking_confirmed, **data):
    async with SessionLocal() as s:
        await send_notification(s, user.id, kind, {"title": "Rooftop", **data})
        await s.commit()


async def test_only_verified_opted_in_people_get_booking_emails(provider):
    yes, unverified, off = await make_user(), await make_user(), await make_user()
    await set_email(unverified, verified=False)
    await set_email(off, notify=False)
    await set_email(yes)
    for u in (yes, unverified, off):
        await notify(u, booking_id="b1")
    await mailer.deliver_due()
    assert [to for to, _ in provider.sent] == [yes.email]


async def test_only_worthwhile_notifications_are_emailed_and_the_link_goes_to_the_ticket(provider):
    user = await make_user()
    await set_email(user)
    await notify(user, NotificationKind.rating_request)  # in-app only
    await notify(user, NotificationKind.booking_confirmed, booking_id="abc-123")
    (row,) = await rows()
    assert "Rooftop" in row.text_body and "/tickets/abc-123" in row.text_body


async def test_switching_emails_off_and_on_through_the_api(client, provider):
    user = await make_user()
    await set_email(user)
    r = await client.put(
        f"{BASE}/me/email-preferences", headers=auth(user), json={"enabled": False}
    )
    assert r.status_code == 204
    await notify(user)
    assert await rows() == []
    me = (await client.get(f"{BASE}/me", headers=auth(user))).json()
    assert me["email_verified"] is True and me["email_notifications"] is False
    await client.put(f"{BASE}/me/email-preferences", headers=auth(user), json={"enabled": True})
    await notify(user)
    assert len(await rows()) == 1
    assert (
        await client.put(f"{BASE}/me/email-preferences", json={"enabled": True})
    ).status_code == 401


# ---- confirming the address ----


def token_in(row):
    found = re.search(r"verify-email\?token=([\w-]+)", row.text_body)
    return found.group(1) if found else None


async def test_registering_sends_a_confirmation_link_that_verifies_the_address_once(
    client, provider
):
    r = await client.post(
        f"{BASE}/auth/register",
        json={
            "email": "new@example.com",
            "password": "s3cret-pass",
            "username": "newbie",
            "full_name": "New Bie",
            "dob": "1995-02-02",
            "accepted_terms": True,
        },
    )
    assert r.status_code == 201
    (row,) = await rows()
    token = token_in(row)
    assert row.to_email == "new@example.com" and token
    assert (
        await client.post(f"{BASE}/auth/email/verify", json={"token": token})
    ).status_code == 204
    async with SessionLocal() as s:
        assert (
            await s.scalars(select(User.email_verified_at).where(User.email == "new@example.com"))
        ).one() is not None
    again = await client.post(f"{BASE}/auth/email/verify", json={"token": token})
    assert again.status_code == 400 and again.json()["code"] == "invalid_link"


async def test_confirmation_links_expire_and_unknown_ones_are_refused(
    client, provider, freeze_time
):
    from datetime import UTC, datetime

    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    freeze_time(now)
    user = await make_user()
    r = await client.post(f"{BASE}/me/email/verify/request", headers=auth(user))
    assert r.status_code == 204
    token = token_in((await rows())[0])
    freeze_time(now + timedelta(hours=25))
    assert (
        await client.post(f"{BASE}/auth/email/verify", json={"token": token})
    ).status_code == 400
    assert (
        await client.post(f"{BASE}/auth/email/verify", json={"token": "x" * 40})
    ).status_code == 400


async def test_an_already_confirmed_person_gets_no_second_link(client, provider):
    user = await make_user()
    await set_email(user)
    assert (
        await client.post(f"{BASE}/me/email/verify/request", headers=auth(user))
    ).status_code == 204
    assert await rows() == []


# ---- the real SMTP sender ----


async def test_the_smtp_sender_builds_a_two_part_message_and_logs_in(monkeypatch):
    seen = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            seen["server"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def ehlo(self):
            seen["ehlo"] = seen.get("ehlo", 0) + 1  # greeted before and after the switch to TLS

        def starttls(self, context):
            seen["tls"] = True

        def login(self, user, password):
            seen["login"] = (user, password)

        def send_message(self, message):
            seen["message"] = message

    monkeypatch.setattr(email_adapter.smtplib, "SMTP", FakeSMTP)
    sender = email_adapter.SmtpEmailSender(
        "smtp.example.com", 587, "u", "p", True, "Party <no-reply@example.com>"
    )
    await sender.send("to@example.com", "Subject", "plain", "<p>html</p>")
    msg = seen["message"]
    assert (
        seen["server"] == ("smtp.example.com", 587) and seen["tls"] and seen["login"] == ("u", "p")
    )
    assert seen["ehlo"] == 2
    assert msg["To"] == "to@example.com" and msg["From"].startswith("Party")
    assert msg.get_body(("plain",)).get_content().strip() == "plain"
    assert "<p>html</p>" in msg.get_body(("html",)).get_content()


def test_the_provider_choice_follows_the_settings(monkeypatch):
    from app.core.config import get_settings

    s = get_settings()
    assert isinstance(email_adapter.get_email_sender(), email_adapter.ConsoleEmailSender)  # dev
    monkeypatch.setattr(s, "smtp_host", "smtp.example.com")
    assert isinstance(email_adapter.get_email_sender(), email_adapter.SmtpEmailSender)
    monkeypatch.setattr(s, "smtp_host", None)
    monkeypatch.setattr(s, "environment", "production")
    assert isinstance(email_adapter.get_email_sender(), email_adapter.NoProvider)


async def test_a_missing_provider_keeps_the_mail_for_later(monkeypatch):
    monkeypatch.setattr(mailer, "get_email_sender", lambda: email_adapter.NoProvider())
    await queue()
    assert (await mailer.deliver_due())["failed"] == 1
    (row,) = await rows()
    assert row.status == EmailStatus.pending and "SMTP_HOST" in (row.last_error or "")
