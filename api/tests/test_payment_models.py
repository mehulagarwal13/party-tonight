import json
import uuid

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy.exc import IntegrityError

from app.adapters.payments import MockGateway
from app.core.db import SessionLocal
from app.models.enums import PaymentStatus
from app.models.payment import Payment, WebhookEvent

gw = MockGateway("secret")


def _body(**over: object) -> bytes:
    event = {
        "event_id": "evt_1",
        "type": "payment.captured",
        "order_id": "o1",
        "payment_id": "p1",
        "amount_paise": 63000,
    } | over
    return json.dumps(event).encode()


async def test_create_order_is_unique_per_call():
    a = await gw.create_order(booking_id=uuid.uuid4(), amount_paise=63000)
    b = await gw.create_order(booking_id=uuid.uuid4(), amount_paise=63000)
    assert a.order_id.startswith("mock_order_") and a.order_id != b.order_id
    assert a.amount_paise == 63000


def test_signature_accepts_exact_body_only():
    body = _body()
    assert gw.verify_webhook(body, gw.sign(body))
    assert not gw.verify_webhook(_body(amount_paise=1), gw.sign(body))  # tampered body
    assert not gw.verify_webhook(body, "0" * 64)
    assert not gw.verify_webhook(body, "")
    assert not MockGateway("other").verify_webhook(body, gw.sign(body))  # wrong secret


def test_parse_event():
    e = gw.parse_event(_body())
    assert (e.event_id, e.type, e.order_id, e.payment_id, e.amount_paise) == (
        "evt_1",
        "payment.captured",
        "o1",
        "p1",
        63000,
    )


async def test_refund_is_idempotent_by_key():
    a = await gw.refund(payment_id="p1", amount_paise=100, idempotency_key="k1")
    b = await gw.refund(payment_id="p1", amount_paise=100, idempotency_key="k1")
    c = await gw.refund(payment_id="p1", amount_paise=100, idempotency_key="k2")
    assert a == b and a.status == "processed" and a.refund_id != c.refund_id


async def _payment(booking_id: uuid.UUID, order: str, pid: str | None = None) -> Payment:
    return Payment(
        booking_id=booking_id, gateway="mock", gateway_order_id=order,
        gateway_payment_id=pid, amount_paise=63000,
    )  # fmt: skip


async def test_payment_defaults_and_unique_keys():
    host, guest = await make_user(), await make_user()
    booking = await make_booking(await make_party(host), guest)
    async with SessionLocal() as s:
        p = await _payment(booking.id, "o1", "p1")
        s.add(p)
        await s.commit()
        assert p.status == PaymentStatus.created
    for order, pid in (("o1", None), ("o2", "p1")):  # duplicate order id, duplicate payment id
        async with SessionLocal() as s:
            s.add(await _payment(booking.id, order, pid))
            with pytest.raises(IntegrityError):
                await s.commit()


async def test_webhook_event_unique_per_provider():
    async with SessionLocal() as s:
        s.add(WebhookEvent(provider="mock", event_id="e1"))
        s.add(WebhookEvent(provider="other", event_id="e1"))  # same id, other provider: fine
        await s.commit()
    async with SessionLocal() as s:
        s.add(WebhookEvent(provider="mock", event_id="e1"))
        with pytest.raises(IntegrityError):
            await s.commit()
