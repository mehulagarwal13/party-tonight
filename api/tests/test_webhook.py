import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import func, select, update

from app.adapters.payments import MockGateway
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, PaymentStatus
from app.models.payment import Payment, WebhookEvent
from app.services import payments as payments_service
from app.services.payments import start_payment

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
URL = "/api/v1/webhooks/payments"
gw = MockGateway(get_settings().payment_webhook_secret)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


@pytest.fixture
def confirms(monkeypatch):
    """Stand-in for dev-b's confirm_booking: records calls and confirms the booking."""
    calls: list[uuid.UUID] = []

    async def fake(session, booking_id):
        calls.append(booking_id)
        await session.execute(
            update(Booking).where(Booking.id == booking_id).values(status=BookingStatus.confirmed)
        )

    monkeypatch.setattr(payments_service, "confirm_booking", fake)
    return calls


@pytest.fixture
def refunds(monkeypatch):
    calls: list[tuple[uuid.UUID, str]] = []

    async def fake(session, booking_id, reason):
        calls.append((booking_id, reason))

    monkeypatch.setattr(payments_service, "refund_booking", fake)
    return calls


async def _order():
    host, guest = await make_user(), await make_user()
    b = await make_booking(
        await make_party(host), guest, status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=10),
    )  # fmt: skip
    async with SessionLocal() as s:
        booking = await s.get(Booking, b.id)
        assert booking is not None
        order = await start_payment(s, booking)
        await s.commit()
    return b.id, order


def _event(order, *, type="payment.captured", event_id=None, amount=None, payment_id="pay_1"):
    return json.dumps(
        {
            "event_id": event_id or uuid.uuid4().hex,
            "type": type,
            "order_id": order.order_id,
            "payment_id": payment_id,
            "amount_paise": order.amount_paise if amount is None else amount,
        }
    ).encode()


async def _post(client, body: bytes, signature: str | None = None):
    sig = gw.sign(body) if signature is None else signature
    return await client.post(URL, content=body, headers={"X-Signature": sig})


async def _payment(booking_id) -> Payment:
    async with SessionLocal() as s:
        p = await s.scalar(select(Payment).where(Payment.booking_id == booking_id))
        assert p is not None
        return p


async def _events() -> int:
    async with SessionLocal() as s:
        return await s.scalar(select(func.count()).select_from(WebhookEvent)) or 0


async def test_captured_event_confirms_the_booking(client, confirms):
    bid, order = await _order()
    r = await _post(client, _event(order))
    assert r.status_code == 200 and r.json() == {"status": "processed"}
    p = await _payment(bid)
    assert p.status == PaymentStatus.captured and p.gateway_payment_id == "pay_1"
    assert confirms == [bid]


async def test_bad_or_missing_signature_is_400_and_changes_nothing(client, confirms):
    bid, order = await _order()
    body = _event(order)
    for sig in ("0" * 64, ""):
        r = await _post(client, body, sig)
        assert r.status_code == 400 and r.json()["code"] == "invalid_signature"
    r = await client.post(URL, content=body)  # no header at all
    assert r.status_code == 400
    r = await _post(client, body, gw.sign(body + b" "))  # signature of another body
    assert r.status_code == 400
    assert (await _payment(bid)).status == PaymentStatus.created
    assert confirms == [] and await _events() == 0


async def test_malformed_payload_is_400(client):
    for body in (b"not json", b"{}", b'{"event_id": "x"}'):
        r = await _post(client, body)
        assert r.status_code == 400 and r.json()["code"] == "invalid_payload"


async def test_replay_is_a_no_op(client, confirms):
    bid, order = await _order()
    body = _event(order, event_id="evt_same")
    assert (await _post(client, body)).json() == {"status": "processed"}
    again = await _post(client, body)
    assert again.status_code == 200 and again.json() == {"status": "duplicate"}
    assert confirms == [bid] and await _events() == 1


async def test_twenty_parallel_identical_events_confirm_once(client, confirms):
    await engine.dispose()  # fresh pool: waiting on a pool made in an earlier loop fails
    bid, order = await _order()
    body = _event(order, event_id="evt_race")
    try:
        rs = await asyncio.gather(*[_post(client, body) for _ in range(20)])
    finally:
        # 20 callers outnumber the pool; waiting binds the pool to this test's event loop.
        await engine.dispose()
    assert [r.status_code for r in rs] == [200] * 20
    assert sorted(r.json()["status"] for r in rs) == ["duplicate"] * 19 + ["processed"]
    assert confirms == [bid] and await _events() == 1
    assert (await _payment(bid)).status == PaymentStatus.captured


async def test_amount_mismatch_is_rejected_and_not_recorded(client, confirms):
    bid, order = await _order()
    r = await _post(client, _event(order, amount=order.amount_paise - 1, event_id="e1"))
    assert r.status_code == 400 and r.json()["code"] == "amount_mismatch"
    assert (await _payment(bid)).status == PaymentStatus.created
    assert confirms == [] and await _events() == 0
    # the right amount with the same event id still works: the bad one left no trace
    assert (await _post(client, _event(order, event_id="e1"))).json() == {"status": "processed"}


async def test_unknown_order_is_rejected(client, confirms):
    _, order = await _order()
    body = json.dumps(
        {"event_id": "e", "type": "payment.captured", "order_id": "nope", "payment_id": "p",
         "amount_paise": order.amount_paise}
    ).encode()  # fmt: skip
    r = await _post(client, body)
    assert r.status_code == 400 and r.json()["code"] == "unknown_order" and confirms == []


async def test_failed_event_marks_failed_and_does_not_confirm(client, confirms):
    bid, order = await _order()
    r = await _post(client, _event(order, type="payment.failed"))
    assert r.status_code == 200
    assert (await _payment(bid)).status == PaymentStatus.failed and confirms == []


async def test_failed_event_never_downgrades_a_captured_payment(client, confirms):
    bid, order = await _order()
    await _post(client, _event(order))
    await _post(client, _event(order, type="payment.failed"))
    assert (await _payment(bid)).status == PaymentStatus.captured


async def test_second_capture_event_does_not_confirm_twice(client, confirms):
    bid, order = await _order()
    await _post(client, _event(order, event_id="a"))
    await _post(client, _event(order, event_id="b"))
    assert confirms == [bid]


async def test_late_payment_is_captured_then_refunded_in_full(client, monkeypatch, refunds):
    async def lapsed(session, booking_id):
        raise ApiError(409, "booking_expired", "Hold expired.")

    monkeypatch.setattr(payments_service, "confirm_booking", lapsed)
    bid, order = await _order()
    r = await _post(client, _event(order))
    assert r.status_code == 200 and r.json() == {"status": "processed"}
    assert (await _payment(bid)).status == PaymentStatus.captured
    assert refunds == [(bid, "admin")]


async def test_unexpected_confirm_error_rolls_everything_back(client, monkeypatch, refunds):
    async def broken(session, booking_id):
        raise ApiError(500, "boom", "Unexpected.")

    monkeypatch.setattr(payments_service, "confirm_booking", broken)
    bid, order = await _order()
    r = await _post(client, _event(order))
    assert r.status_code == 500
    assert (await _payment(bid)).status == PaymentStatus.created
    assert refunds == [] and await _events() == 0  # the gateway can retry later
