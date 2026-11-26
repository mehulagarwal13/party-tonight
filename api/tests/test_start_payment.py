import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import func, select

from app.core import clock
from app.core.db import SessionLocal
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, PaymentStatus
from app.models.payment import Payment
from app.services.payments import start_payment

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def _pending(*, fee: int = 3000, hold: timedelta | None = timedelta(minutes=10)):
    host, guest = await make_user(), await make_user()
    party = await make_party(host)
    b = await make_booking(
        party,
        guest,
        status=BookingStatus.pending_payment,
        hold_expires_at=NOW + hold if hold else None,
    )
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        assert row is not None
        row.fee_paise = fee
        await s.commit()
    return b.id


async def _start(booking_id):
    async with SessionLocal() as s:
        booking = await s.get(Booking, booking_id)
        order = await start_payment(s, booking)
        await s.commit()
        return order


async def _count(booking_id) -> int:
    async with SessionLocal() as s:
        q = select(func.count()).select_from(Payment).where(Payment.booking_id == booking_id)
        return await s.scalar(q) or 0


async def test_amount_is_ticket_plus_fee_and_row_is_created():
    bid = await _pending()
    order = await _start(bid)
    async with SessionLocal() as s:
        booking = await s.get(Booking, bid)
        pay = await s.scalar(select(Payment).where(Payment.booking_id == bid))
    assert order.amount_paise == booking.amount_paise + 3000
    assert pay.gateway_order_id == order.order_id and pay.status == PaymentStatus.created
    assert pay.amount_paise == order.amount_paise


async def test_second_call_returns_the_same_order():
    bid = await _pending()
    assert await _start(bid) == await _start(bid)
    assert await _count(bid) == 1


async def test_parallel_calls_make_one_order():
    bid = await _pending()
    orders = await asyncio.gather(*[_start(bid) for _ in range(10)], return_exceptions=True)
    assert not [o for o in orders if isinstance(o, Exception)], orders
    assert len({o.order_id for o in orders}) == 1
    assert await _count(bid) == 1


@pytest.mark.parametrize(
    "status",
    [BookingStatus.requested, BookingStatus.confirmed, BookingStatus.expired,
     BookingStatus.cancelled_by_guest],
)  # fmt: skip
async def test_only_pending_payment_can_pay(status):
    host, guest = await make_user(), await make_user()
    b = await make_booking(await make_party(host), guest, status=status)
    with pytest.raises(ApiError) as e:
        await _start(b.id)
    assert e.value.code == "not_payable"
    assert await _count(b.id) == 0


async def test_expired_hold_is_rejected_at_the_boundary():
    bid = await _pending(hold=timedelta(0))  # hold ends exactly now
    with pytest.raises(ApiError) as e:
        await _start(bid)
    assert e.value.code == "booking_expired" and await _count(bid) == 0
    assert clock.utcnow() == NOW


async def test_free_booking_has_nothing_to_pay():
    host, guest = await make_user(), await make_user()
    party = await make_party(host, tiers=[("Free", 0, 10, 0)])
    b = await make_booking(
        party,
        guest,
        status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=5),
    )
    with pytest.raises(ApiError) as e:
        await _start(b.id)
    assert e.value.code == "nothing_to_pay"


async def test_failed_payment_allows_a_retry_with_a_new_order():
    bid = await _pending()
    first = await _start(bid)
    async with SessionLocal() as s:
        pay = await s.scalar(select(Payment).where(Payment.booking_id == bid))
        pay.status = PaymentStatus.failed
        await s.commit()
    second = await _start(bid)
    assert second.order_id != first.order_id and await _count(bid) == 2


async def test_already_paid_booking_cannot_pay_again():
    bid = await _pending()
    await _start(bid)
    async with SessionLocal() as s:
        pay = await s.scalar(select(Payment).where(Payment.booking_id == bid))
        pay.status = PaymentStatus.captured
        await s.commit()
    with pytest.raises(ApiError) as e:
        await _start(bid)
    assert e.value.code == "already_paid"
