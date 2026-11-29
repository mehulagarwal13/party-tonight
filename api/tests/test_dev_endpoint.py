import importlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import select, update

from app.core import config
from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus, PaymentStatus
from app.models.payment import Payment
from app.routers import dev as dev_router_module
from app.services import payments as payments_service
from app.services.payments import start_payment

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


@pytest.fixture
def confirms(monkeypatch):
    calls: list[uuid.UUID] = []

    async def fake(session, booking_id):
        calls.append(booking_id)
        await session.execute(
            update(Booking).where(Booking.id == booking_id).values(status=BookingStatus.confirmed)
        )

    monkeypatch.setattr(payments_service, "confirm_booking", fake)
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


async def _status(booking_id) -> PaymentStatus:
    async with SessionLocal() as s:
        p = await s.scalar(select(Payment).where(Payment.booking_id == booking_id))
        assert p is not None
        return p.status


async def test_success_goes_through_the_real_handler(client, confirms):
    bid, order = await _order()
    r = await client.post(f"/api/v1/dev/mock-pay/{order.order_id}")
    assert r.status_code == 200
    assert r.json()["status"] == "processed" and r.json()["outcome"] == "success"
    assert await _status(bid) == PaymentStatus.captured and confirms == [bid]


async def test_fail_outcome_marks_failed_and_does_not_confirm(client, confirms):
    bid, order = await _order()
    r = await client.post(f"/api/v1/dev/mock-pay/{order.order_id}?outcome=fail")
    assert r.status_code == 200
    assert await _status(bid) == PaymentStatus.failed and confirms == []


async def test_paying_twice_confirms_once(client, confirms):
    bid, order = await _order()
    await client.post(f"/api/v1/dev/mock-pay/{order.order_id}")
    await client.post(f"/api/v1/dev/mock-pay/{order.order_id}")
    assert confirms == [bid]


async def test_unknown_order_and_bad_outcome(client):
    assert (await client.post("/api/v1/dev/mock-pay/nope")).status_code == 404
    _, order = await _order()
    r = await client.post(f"/api/v1/dev/mock-pay/{order.order_id}?outcome=maybe")
    assert r.status_code == 422


def test_router_is_absent_outside_dev(monkeypatch):
    staging = config.Settings(
        environment="staging",
        jwt_secret="x" * 40,
        payment_webhook_secret="y" * 40,
        id_hash_secret="z" * 40,
        enforce_trust_gates=True,
        require_id_evidence=True,
        web_base_url="https://app.example.com",
        payment_provider="razorpay",
        razorpay_key_id="rzp_test_x",
        razorpay_key_secret="s" * 20,
    )
    monkeypatch.setattr(config, "get_settings", lambda: staging)
    try:
        assert importlib.reload(dev_router_module).router is None  # main.py skips it
    finally:
        monkeypatch.undo()
        assert importlib.reload(dev_router_module).router is not None
