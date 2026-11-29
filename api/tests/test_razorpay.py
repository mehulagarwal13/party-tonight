"""The Razorpay adapter, against a fake HTTP server (no network, no keys)."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import select

from app.adapters.payments import RazorpayGateway
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, PaymentStatus
from app.models.party import TicketTier
from app.models.payment import Payment
from app.services.payments import start_payment

SECRET = "whsec_test_secret"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def gateway(handler):
    return RazorpayGateway("rzp_test_key", "rzp_test_secret", SECRET, httpx.MockTransport(handler))


def sign(body: bytes) -> str:
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def captured_body(order="order_1", payment="pay_1", amount=52500, created=1700000000):
    return json.dumps(
        {
            "entity": "event",
            "event": "payment.captured",
            "created_at": created,
            "payload": {
                "payment": {
                    "entity": {
                        "id": payment,
                        "order_id": order,
                        "amount": amount,
                        "status": "captured",
                    }
                }
            },
        }  # fmt: skip
    ).encode()


async def test_an_order_is_created_with_the_right_amount_and_basic_auth():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"] = str(request.url), request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "order_abc", "amount": 52500})

    booking_id = uuid.uuid4()
    order = await gateway(handler).create_order(booking_id=booking_id, amount_paise=52500)
    assert order.order_id == "order_abc" and order.amount_paise == 52500
    assert seen["url"] == "https://api.razorpay.com/v1/orders" and seen["auth"].startswith("Basic ")
    assert seen["body"]["amount"] == 52500 and seen["body"]["currency"] == "INR"
    assert (
        seen["body"]["notes"]["booking_id"] == str(booking_id)
        and len(seen["body"]["receipt"]) <= 40
    )


async def test_a_provider_error_or_timeout_is_a_clean_502_not_a_crash():
    with pytest.raises(ApiError) as e:
        await gateway(lambda r: httpx.Response(500, json={})).create_order(
            booking_id=uuid.uuid4(), amount_paise=100
        )
    assert e.value.status_code == 502 and e.value.code == "payment_unavailable"

    def boom(request):
        raise httpx.ConnectTimeout("slow")

    with pytest.raises(ApiError) as e:
        await gateway(boom).create_order(booking_id=uuid.uuid4(), amount_paise=100)
    assert e.value.status_code == 502


def test_the_webhook_signature_is_checked_on_the_raw_body():
    gw = gateway(lambda r: httpx.Response(200))
    body = captured_body()
    assert gw.verify_webhook(body, sign(body))
    assert not gw.verify_webhook(body + b" ", sign(body))  # one changed byte
    assert not gw.verify_webhook(body, "0" * 64) and not gw.verify_webhook(body, "")


def test_events_are_parsed_and_unknown_ones_ignored():
    gw = gateway(lambda r: httpx.Response(200))
    event = gw.parse_event(captured_body(), "evt_header_1")
    assert (event.type, event.order_id, event.payment_id, event.amount_paise) == (
        "payment.captured",
        "order_1",
        "pay_1",
        52500,
    )
    assert event.event_id == "evt_header_1"
    again = gw.parse_event(captured_body())  # no header: a stable id from the body, same on a retry
    assert again.event_id == gw.parse_event(captured_body()).event_id
    failed = json.dumps(
        {
            "event": "payment.failed",
            "payload": {
                "payment": {"entity": {"id": "pay_2", "order_id": "order_2", "amount": 100}}
            },
        }
    ).encode()
    assert gw.parse_event(failed).type == "payment.failed"
    assert gw.parse_event(json.dumps({"event": "order.paid", "payload": {}}).encode()) is None
    with pytest.raises(KeyError):
        gw.parse_event(json.dumps({"event": "payment.captured", "payload": {}}).encode())


async def test_a_refund_is_made_once_per_key_even_if_asked_twice():
    made = []
    store: dict[str, dict] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"items": list(store.values())})
        body = json.loads(request.content)
        made.append(body)
        item = {
            "id": f"rfnd_{len(made)}",
            "status": "pending",
            "receipt": body["receipt"],
            "amount": body["amount"],
        }
        store[body["receipt"]] = item
        return httpx.Response(200, json=item)

    gw = gateway(handler)
    one = await gw.refund(payment_id="pay_1", amount_paise=2500, idempotency_key="booking-1:admin")
    two = await gw.refund(payment_id="pay_1", amount_paise=2500, idempotency_key="booking-1:admin")
    assert (
        one.refund_id == two.refund_id == "rfnd_1" and one.status == "processed"
    )  # pending is accepted
    assert len(made) == 1 and made[0]["amount"] == 2500 and made[0]["speed"] == "normal"
    other = await gw.refund(payment_id="pay_1", amount_paise=100, idempotency_key="booking-2:admin")
    assert other.refund_id == "rfnd_2" and len(made) == 2


async def test_a_failed_refund_is_reported_as_failed():
    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"items": []})
        return httpx.Response(200, json={"id": "rfnd_x", "status": "failed"})

    out = await gateway(handler).refund(payment_id="pay_1", amount_paise=100, idempotency_key="k")
    assert out.status == "failed"


# ---- through the real webhook route and booking code ----


@pytest.fixture
def razorpay_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "payment_provider", "razorpay")
    monkeypatch.setattr(s, "razorpay_key_id", "rzp_test_key")
    monkeypatch.setattr(s, "razorpay_key_secret", "rzp_test_secret")
    monkeypatch.setattr(s, "payment_webhook_secret", SECRET)


async def test_a_razorpay_capture_confirms_the_booking_through_the_webhook(
    client, razorpay_on, freeze_time, monkeypatch
):
    freeze_time(NOW)
    monkeypatch.setattr(
        "app.services.payments.get_gateway",
        lambda: gateway(lambda r: httpx.Response(200, json={"id": "order_live1", "amount": 52500})),
    )
    party = await make_party(
        await make_user(), start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 5, 0)]
    )
    booking = await make_booking(
        party,
        await make_user(),
        status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=5),
    )
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        row.fee_paise = 2500  # type: ignore[union-attr]
        (await s.scalars(select(TicketTier))).one().held = 1
        order = await start_payment(s, row)  # type: ignore[arg-type]
        await s.commit()
    assert order.order_id == "order_live1"
    body = captured_body(order="order_live1", payment="pay_live1", amount=52500)
    headers = {"X-Razorpay-Signature": sign(body), "X-Razorpay-Event-Id": "evt_1"}
    r = await client.post("/api/v1/webhooks/payments", content=body, headers=headers)
    assert r.status_code == 200 and r.json() == {"status": "processed"}
    again = await client.post("/api/v1/webhooks/payments", content=body, headers=headers)
    assert again.json() == {"status": "duplicate"}  # a retried delivery changes nothing
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).status == BookingStatus.confirmed  # type: ignore[union-attr]
        pay = (await s.scalars(select(Payment))).one()
        assert pay.status == PaymentStatus.captured and pay.gateway_payment_id == "pay_live1"
    wrong = await client.post(
        "/api/v1/webhooks/payments", content=body, headers={"X-Razorpay-Signature": "0" * 64}
    )
    assert wrong.status_code == 400
    other = json.dumps({"event": "order.paid", "payload": {}}).encode()
    ignored = await client.post(
        "/api/v1/webhooks/payments", content=other, headers={"X-Razorpay-Signature": sign(other)}
    )
    assert ignored.status_code == 200 and ignored.json() == {"status": "ignored"}


async def test_the_pay_endpoint_tells_the_web_app_which_checkout_to_open(
    client, razorpay_on, freeze_time, monkeypatch
):
    from factories.users import auth

    freeze_time(NOW)
    monkeypatch.setattr(
        "app.services.payments.get_gateway",
        lambda: gateway(lambda r: httpx.Response(200, json={"id": "order_live2", "amount": 52500})),
    )
    party = await make_party(
        await make_user(), start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 5, 0)]
    )
    guest = await make_user()
    booking = await make_booking(
        party,
        guest,
        status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=5),
    )
    async with SessionLocal() as s:
        (await s.get(Booking, booking.id)).fee_paise = 2500  # type: ignore[union-attr]
        await s.commit()
    r = await client.post(f"/api/v1/bookings/{booking.id}/pay", headers=auth(guest))
    assert r.status_code == 200
    out = r.json()
    assert (
        out["provider"] == "razorpay"
        and out["key_id"] == "rzp_test_key"
        and out["order_id"] == "order_live2"
    )
    assert "rzp_test_secret" not in r.text  # the secret never leaves the server


def test_outside_dev_the_test_gateway_is_refused():
    from app.core.config import Settings

    good = dict(
        environment="production", jwt_secret="x" * 40, payment_webhook_secret="y" * 40, id_hash_secret="z" * 40,
        enforce_trust_gates=True, require_id_evidence=True, web_base_url="https://app.example.com",
        payment_provider="razorpay", razorpay_key_id="rzp_live_x", razorpay_key_secret="s" * 20,
    )  # fmt: skip
    assert Settings(**good).payment_provider == "razorpay"  # type: ignore[arg-type]
    for bad in (
        {"payment_provider": "mock"},
        {"razorpay_key_id": None},
        {"razorpay_key_secret": None},
    ):
        with pytest.raises(ValueError):
            Settings(**(good | bad))  # type: ignore[arg-type]
