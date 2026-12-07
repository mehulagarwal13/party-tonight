import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from factories.users import auth, make_user
from sqlalchemy import select

from app.adapters.push import PushGone
from app.core import clock
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.enums import NotificationKind, PushStatus
from app.models.push import PushOutbox, PushSubscription
from app.scripts.vapid import make
from app.services import push
from app.services.notifications import send_notification

BASE = "/api/v1"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
ENDPOINT = "https://fcm.googleapis.com/send/abc123xyz-secret-endpoint"
SUB = {"endpoint": ENDPOINT, "keys": {"p256dh": "BPubKeyPubKeyPubKey", "auth": "authsecret"}}


@pytest.fixture
def push_on(monkeypatch):
    public, private = make()
    s = get_settings()
    monkeypatch.setattr(s, "vapid_public_key", public)
    monkeypatch.setattr(s, "vapid_private_key", private)
    return public


class Recorder:
    def __init__(self):
        self.sent: list[tuple[str, dict]] = []
        self.gone: set[str] = set()
        self.fail: set[str] = set()
        self.delay = 0.0

    async def send(self, subscription, payload):
        if self.delay:
            await asyncio.sleep(self.delay)
        if subscription["endpoint"] in self.gone:
            raise PushGone
        if subscription["endpoint"] in self.fail:
            raise RuntimeError("push service down")
        self.sent.append((subscription["endpoint"], payload))


@pytest.fixture
def sender(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(push, "get_push_sender", lambda: rec)
    return rec


async def subscribe(client, user, **over):
    return await client.post(f"{BASE}/me/push", headers=auth(user), json={**SUB, **over})


def test_the_keys_made_by_the_script_can_sign_for_the_browser(push_on):
    from py_vapid import Vapid

    v = Vapid.from_string(get_settings().vapid_private_key)
    headers = v.sign(
        {"sub": "mailto:a@example.com", "aud": "https://fcm.googleapis.com", "exp": 4102444800}
    )
    assert (
        headers["Authorization"].startswith("vapid ")
        and push_on.startswith("B")
        and len(push_on) == 87
    )


async def test_the_app_learns_whether_alerts_are_on_and_gets_only_the_public_key(client, push_on):
    r = (await client.get(f"{BASE}/push/config")).json()
    assert r["enabled"] is True and r["public_key"] == push_on
    assert get_settings().vapid_private_key not in str(r)


async def test_alerts_are_off_when_no_keys_are_set(client):
    r = (await client.get(f"{BASE}/push/config")).json()
    assert r == {"enabled": False, "public_key": None}


async def test_a_device_signs_up_once_moves_between_people_and_can_be_removed_by_its_owner(client):
    a, b = await make_user(), await make_user()
    assert (await client.post(f"{BASE}/me/push", json=SUB)).status_code == 401
    assert (await subscribe(client, a)).status_code == 204
    assert (await subscribe(client, a)).status_code == 204  # again: still one
    for not_a_push_service in (
        "https://evil.example/x",
        "https://fcm.googleapis.com.evil.example/x",
    ):
        r = await subscribe(client, a, endpoint=not_a_push_service)
        assert r.status_code == 422  # the worker would POST there
    async with SessionLocal() as s:
        assert len((await s.scalars(select(PushSubscription))).all()) == 1
    stranger_remove = await client.post(
        f"{BASE}/me/push/unsubscribe", headers=auth(b), json={"endpoint": ENDPOINT}
    )
    assert stranger_remove.status_code == 204
    async with SessionLocal() as s:
        assert (
            len((await s.scalars(select(PushSubscription))).all()) == 1
        )  # not b's device: untouched
    await subscribe(client, b)  # the phone is now b's (a shared device signed in as b)
    async with SessionLocal() as s:
        (row,) = (await s.scalars(select(PushSubscription))).all()
        assert row.user_id == b.id
    assert (
        await client.post(
            f"{BASE}/me/push/unsubscribe", headers=auth(b), json={"endpoint": ENDPOINT}
        )
    ).status_code == 204
    async with SessionLocal() as s:
        assert (await s.scalars(select(PushSubscription))).all() == []


async def test_only_secure_addresses_are_accepted_and_devices_are_capped(client):
    user = await make_user()
    assert (
        await subscribe(client, user, endpoint="http://fcm.googleapis.com/not-secure-address")
    ).status_code == 422
    for i in range(push.MAX_DEVICES):
        assert (
            await subscribe(
                client, user, endpoint=f"https://fcm.googleapis.com/device-number-{i:02d}"
            )
        ).status_code == 204
    over = await subscribe(client, user, endpoint="https://fcm.googleapis.com/one-more-device-0")
    assert over.status_code == 409 and over.json()["code"] == "too_many_devices"


async def notify(user, kind=NotificationKind.request_approved, **data):
    async with SessionLocal() as s:
        await send_notification(s, user.id, kind, {"title": "Rooftop", **data})
        await s.commit()


async def test_an_alert_is_queued_only_when_push_is_on_the_kind_matters_and_there_is_a_device(
    client, push_on
):
    user = await make_user()
    await notify(user)  # no device yet
    await subscribe(client, user)
    await notify(user, NotificationKind.rating_request)  # not worth a buzz
    await notify(user, booking_id="b-1")
    async with SessionLocal() as s:
        (row,) = (await s.scalars(select(PushOutbox))).all()
        assert (
            row.user_id == user.id and row.title == "Request approved" and "/tickets/b-1" in row.url
        )


async def test_nothing_is_queued_when_push_is_off(client):
    user = await make_user()
    await subscribe(client, user)
    await notify(user)
    async with SessionLocal() as s:
        assert (await s.scalars(select(PushOutbox))).all() == []


async def test_delivery_reaches_every_device_and_forgets_dead_ones(client, push_on, sender):
    user = await make_user()
    await subscribe(client, user)
    await subscribe(client, user, endpoint="https://fcm.googleapis.com/second-device-address")
    await subscribe(client, user, endpoint="https://fcm.googleapis.com/dead-device-address-x")
    sender.gone.add("https://fcm.googleapis.com/dead-device-address-x")
    await notify(user, booking_id="b-9")
    assert await push.deliver_due() == {"sent": 1, "failed": 0}
    assert sorted(e for e, _ in sender.sent) == sorted(
        [ENDPOINT, "https://fcm.googleapis.com/second-device-address"]
    )
    assert (
        sender.sent[0][1]["title"] == "Request approved"
        and "/tickets/b-9" in sender.sent[0][1]["url"]
    )
    async with SessionLocal() as s:
        left = [r.endpoint for r in (await s.scalars(select(PushSubscription))).all()]
        assert "https://fcm.googleapis.com/dead-device-address-x" not in left and len(left) == 2
        assert (await s.scalars(select(PushOutbox.status))).one() == PushStatus.sent
    assert await push.deliver_due() == {"sent": 0, "failed": 0}  # nothing is sent twice


async def test_a_push_service_outage_is_retried_then_given_up_on(
    client, push_on, sender, freeze_time
):
    freeze_time(NOW)
    user = await make_user()
    await subscribe(client, user)
    sender.fail.add(ENDPOINT)
    await notify(user)
    assert (await push.deliver_due())["failed"] == 1
    assert await push.deliver_due() == {"sent": 0, "failed": 0}  # waits before trying again
    for i in range(1, push.MAX_ATTEMPTS):
        freeze_time(NOW + timedelta(hours=i))
        await push.deliver_due()
    async with SessionLocal() as s:
        row = (await s.scalars(select(PushOutbox))).one()
        assert row.status == PushStatus.failed and row.attempts == push.MAX_ATTEMPTS
    assert clock.utcnow() > NOW


async def test_two_workers_never_send_the_same_alert_twice(client, push_on, sender):
    user = await make_user()
    await subscribe(client, user)
    sender.delay = 0.15
    for _ in range(3):
        await notify(user)
    await asyncio.gather(push.deliver_due(), push.deliver_due())
    assert len(sender.sent) == 3  # one device, three alerts, each once


async def test_a_person_with_no_devices_left_just_has_the_alert_closed(client, push_on, sender):
    user = await make_user()
    await subscribe(client, user)
    await notify(user)
    await client.post(
        f"{BASE}/me/push/unsubscribe", headers=auth(user), json={"endpoint": ENDPOINT}
    )
    assert (await push.deliver_due())["sent"] == 1 and sender.sent == []
