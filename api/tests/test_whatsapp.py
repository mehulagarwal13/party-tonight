"""WhatsApp alerts: opt-in with a confirmed phone, queued once, sent by the worker with retries."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.adapters import whatsapp as adapter
from app.adapters.whatsapp import FakeWhatsApp, WhatsAppError
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.enums import NotificationKind, PushStatus
from app.models.whatsapp import WhatsAppOutbox
from app.services import whatsapp
from app.services.notifications import send_notification

NOW = datetime(2026, 12, 12, 14, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _on(monkeypatch, freeze_time):
    freeze_time(NOW)
    monkeypatch.setattr(get_settings(), "whatsapp_backend", "fake")
    FakeWhatsApp.sent.clear()


async def opted_in():
    user = await make_user(phone_verified=True)
    async with SessionLocal() as s:
        await whatsapp.set_alerts(s, user.id, True)
        await s.commit()
    return user


async def notify(user, kind=NotificationKind.booking_confirmed, booking_id=None):
    async with SessionLocal() as s:
        await send_notification(
            s,
            user.id,
            kind,
            {"title": "Rooftop jam", "booking_id": str(booking_id or uuid.uuid4())},
        )
        await s.commit()


async def outbox(user):
    async with SessionLocal() as s:
        return list(
            (await s.scalars(select(WhatsAppOutbox).where(WhatsAppOutbox.user_id == user.id))).all()
        )


async def test_switching_on_needs_a_confirmed_phone(client):
    plain = await make_user()
    r = await client.put("/api/v1/me/whatsapp", json={"enabled": True}, headers=auth(plain))
    assert (r.status_code, r.json()["code"]) == (409, "phone_not_verified")
    phoned = await make_user(phone_verified=True)
    r = await client.put("/api/v1/me/whatsapp", json={"enabled": True}, headers=auth(phoned))
    assert r.status_code == 204
    me = (await client.get("/api/v1/me", headers=auth(phoned))).json()
    assert (me["whatsapp_alerts"], me["whatsapp_available"]) == (True, True)


async def test_a_ticket_goes_once_to_the_phone_and_never_to_someone_who_did_not_opt_in():
    user, other = await opted_in(), await make_user(phone_verified=True)
    booking = uuid.uuid4()
    await notify(user, booking_id=booking)
    await notify(other)
    await notify(user, NotificationKind.new_message)  # not a WhatsApp kind
    assert [m.template for m in await outbox(user)] == [whatsapp.TICKET]
    assert await outbox(other) == []
    assert await whatsapp.deliver_due() == {"sent": 1, "failed": 0}
    to, template, params = FakeWhatsApp.sent[0]
    assert (to, template, params[0]) == (user.phone, "pp_ticket", "Rooftop jam")
    assert params[1].endswith(f"/tickets/{booking}")
    assert await whatsapp.deliver_due() == {"sent": 0, "failed": 0}


async def test_switching_off_before_it_goes_means_it_never_goes():
    user = await opted_in()
    await notify(user)
    async with SessionLocal() as s:
        await whatsapp.set_alerts(s, user.id, False)
        await s.commit()
    await whatsapp.deliver_due()
    assert FakeWhatsApp.sent == []


async def test_starts_soon_goes_once_for_parties_within_two_hours():
    host, user = await make_user(is_host=True), await opted_in()
    soon = await make_party(
        host, start_at=NOW + timedelta(hours=1), end_at=NOW + timedelta(hours=5)
    )
    later = await make_party(
        host, start_at=NOW + timedelta(hours=3), end_at=NOW + timedelta(hours=6)
    )
    await make_booking(soon, user)
    await make_booking(later, user)
    for _ in range(2):
        async with SessionLocal() as s:
            await whatsapp.remind_starting_soon(s, NOW)
            await s.commit()
    rows = await outbox(user)
    assert [(m.template, m.params[1]) for m in rows] == [(whatsapp.STARTS_SOON, "8:30 PM")]


async def test_a_failure_is_retried_then_given_up_and_a_refusal_is_not_retried(monkeypatch):
    user = await opted_in()
    await notify(user)
    await notify(user, booking_id=uuid.uuid4())

    class Down:
        async def send(self, to, template, params):
            raise WhatsAppError("WhatsApp said 500", retry=True)

    monkeypatch.setattr(whatsapp, "get_whatsapp_sender", lambda: Down())
    assert await whatsapp.deliver_due() == {"sent": 0, "failed": 2}
    rows = await outbox(user)
    assert all(m.status == PushStatus.pending and m.attempts == 1 for m in rows)

    class Refuses:
        async def send(self, to, template, params):
            raise WhatsAppError("WhatsApp said 400", retry=False)

    monkeypatch.setattr(whatsapp, "get_whatsapp_sender", lambda: Refuses())
    async with SessionLocal() as s:  # due again now
        for m in await s.scalars(select(WhatsAppOutbox)):
            m.next_attempt_at = NOW
        await s.commit()
    await whatsapp.deliver_due()
    assert {m.status for m in await outbox(user)} == {PushStatus.failed}


async def test_nothing_is_queued_while_whatsapp_is_off(monkeypatch):
    user = await opted_in()
    monkeypatch.setattr(get_settings(), "whatsapp_backend", "off")
    await notify(user)
    assert await outbox(user) == []
    assert adapter.whatsapp_enabled() is False
