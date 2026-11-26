import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import select

from app.adapters.payments import GatewayRefund
from app.core.db import SessionLocal
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    CancellationPolicy,
    PaymentStatus,
    RefundReason,
    RefundStatus,
)
from app.models.payment import Payment
from app.models.refund import Refund
from app.services.refunds import (
    compute_refund,
    refund_all_for_party,
    refund_booking,
    refund_preview,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
F, M, S = CancellationPolicy.flexible, CancellationPolicy.moderate, CancellationPolicy.strict
H = timedelta(hours=1)


def pct(policy, ahead, actor="guest", ticket=10000, fee=500):
    r = compute_refund(
        policy=policy,
        start_at=NOW + ahead,
        now=NOW,
        actor=actor,
        ticket_paise=ticket,
        fee_paise=fee,
    )
    return r.percent


# ---------- the whole refund table, every cell and both boundaries ----------


@pytest.mark.parametrize(
    "ahead,flexible,moderate,strict",
    [
        (timedelta(days=30), 100, 100, 50),
        (72 * H, 100, 100, 50),  # exactly 72 h: the better window
        (72 * H - timedelta(seconds=1), 100, 50, 0),
        (48 * H, 100, 50, 0),
        (24 * H, 100, 50, 0),  # exactly 24 h: still the middle window
        (24 * H - timedelta(seconds=1), 50, 0, 0),
        (H, 50, 0, 0),
        (timedelta(seconds=1), 50, 0, 0),
        (timedelta(0), 0, 0, 0),  # the party is starting
        (-H, 0, 0, 0),  # already started
    ],
)
def test_guest_cancellation_table(ahead, flexible, moderate, strict):
    assert (pct(F, ahead), pct(M, ahead), pct(S, ahead)) == (flexible, moderate, strict)


def test_the_platform_fee_is_never_refunded_when_a_guest_cancels():
    r = compute_refund(
        policy=F, start_at=NOW + 100 * H, now=NOW, actor="guest", ticket_paise=50000, fee_paise=2500
    )
    assert (r.ticket_refund_paise, r.fee_refund_paise, r.total_paise) == (50000, 0, 50000)


@pytest.mark.parametrize("actor", ["host", "admin"])
@pytest.mark.parametrize("ahead", [timedelta(days=30), H, timedelta(0), -H])
def test_host_and_admin_refunds_are_always_complete(actor, ahead):
    r = compute_refund(
        policy=S, start_at=NOW + ahead, now=NOW, actor=actor, ticket_paise=50000, fee_paise=2500
    )
    assert (r.ticket_refund_paise, r.fee_refund_paise, r.percent) == (50000, 2500, 100)


@pytest.mark.parametrize("ticket,expected", [(99, 50), (1, 1), (101, 51), (100, 50), (0, 0)])
def test_part_refunds_round_half_up_in_paise(ticket, expected):
    r = compute_refund(
        policy=S, start_at=NOW + 100 * H, now=NOW, actor="guest", ticket_paise=ticket, fee_paise=0
    )
    assert r.ticket_refund_paise == expected


# ---------- refund_booking ----------


class FakeGateway:
    def __init__(self, status="processed"):
        self.calls, self.status = [], status

    async def create_order(self, **_): ...
    def verify_webhook(self, *_): ...
    def parse_event(self, *_): ...

    async def refund(self, *, payment_id, amount_paise, idempotency_key):
        self.calls.append((payment_id, amount_paise, idempotency_key))
        return GatewayRefund(refund_id=f"gw_{len(self.calls)}", status=self.status)


async def paid_booking(
    freeze_time, *, ahead=48 * H, policy=M, ticket=50000, fee=2500, status=BookingStatus.confirmed
):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(
        host, start_at=NOW + ahead, cancellation_policy=policy, tiers=[("Regular", ticket, 20, 0)]
    )
    booking = await make_booking(party, await make_user(), status=status)
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        row.amount_paise, row.fee_paise = ticket, fee  # type: ignore[union-attr]
        s.add(
            Payment(
                booking_id=booking.id,
                gateway="mock",
                gateway_order_id=f"o_{booking.id}",
                gateway_payment_id=f"p_{booking.id}",
                status=PaymentStatus.captured,
                amount_paise=ticket + fee,
            )
        )
        await s.commit()
    return party, booking


async def refunds_of(booking):
    async with SessionLocal() as s:
        return (await s.scalars(select(Refund).where(Refund.booking_id == booking.id))).all()


async def payment_of(booking):
    async with SessionLocal() as s:
        return (await s.scalars(select(Payment).where(Payment.booking_id == booking.id))).one()


async def test_guest_cancel_refunds_by_policy_and_updates_the_payment(freeze_time):
    _, booking = await paid_booking(
        freeze_time, ahead=48 * H, policy=M
    )  # moderate, 48 h: half the ticket
    gw = FakeGateway()
    async with SessionLocal() as s:
        out = await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)
        await s.commit()
    assert (out.amount_paise, out.status) == (25000, "processed")
    assert gw.calls == [(f"p_{booking.id}", 25000, f"{booking.id}:guest_cancel")]
    (row,) = await refunds_of(booking)
    assert (row.ticket_paise, row.fee_paise, row.amount_paise, row.status, row.gateway_ref) == (
        25000,
        0,
        25000,
        RefundStatus.processed,
        "gw_1",
    )
    assert (await payment_of(booking)).status == PaymentStatus.partially_refunded


async def test_host_cancel_gives_everything_back(freeze_time):
    _, booking = await paid_booking(freeze_time, ahead=2 * H, policy=S)
    gw = FakeGateway()
    async with SessionLocal() as s:
        out = await refund_booking(s, booking.id, RefundReason.host_cancel, gw)
        await s.commit()
    assert out.amount_paise == 52500 and gw.calls[0][1] == 52500
    assert (await payment_of(booking)).status == PaymentStatus.refunded


async def test_a_repeat_call_returns_the_same_refund_and_never_pays_twice(freeze_time):
    _, booking = await paid_booking(freeze_time)
    gw = FakeGateway()
    async with SessionLocal() as s:
        first = await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)
        await s.commit()
    async with SessionLocal() as s:
        second = await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)
        await s.commit()
    assert first == second and len(gw.calls) == 1 and len(await refunds_of(booking)) == 1


async def test_parallel_calls_make_one_refund(freeze_time):
    _, booking = await paid_booking(freeze_time)
    gw = FakeGateway()

    async def go():
        async with SessionLocal() as s:
            out = await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)
            await s.commit()
            return out

    results = await asyncio.gather(*[go() for _ in range(5)])
    assert (
        len({r.refund_id for r in results}) == 1
        and len(await refunds_of(booking)) == 1
        and len(gw.calls) == 1
    )


async def test_total_refunds_can_never_exceed_what_was_paid(freeze_time):
    _, booking = await paid_booking(freeze_time, ahead=48 * H, policy=M)
    gw = FakeGateway()
    async with SessionLocal() as s:
        await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)  # 25000 back
        top_up = await refund_booking(
            s, booking.id, RefundReason.admin, gw
        )  # admin wants all 52500
        await s.commit()
    assert top_up.amount_paise == 52500 - 25000  # only the remainder
    assert sum(r.amount_paise for r in await refunds_of(booking)) == 52500
    assert (await payment_of(booking)).status == PaymentStatus.refunded
    async with (
        SessionLocal() as s
    ):  # a third attempt with yet another reason has nothing left to give
        third = await refund_booking(s, booking.id, RefundReason.host_cancel, gw)
        await s.commit()
    assert (
        third.amount_paise == 0 and len(gw.calls) == 2
    )  # recorded, but the gateway was not called


async def test_a_policy_that_gives_nothing_back_leaves_the_payment_untouched(freeze_time):
    _, booking = await paid_booking(freeze_time, ahead=H, policy=S)  # strict, 1 h before: 0%
    gw = FakeGateway()
    async with SessionLocal() as s:
        out = await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)
        await s.commit()
    assert out.amount_paise == 0 and out.status == "processed" and gw.calls == []
    assert (await payment_of(booking)).status == PaymentStatus.captured  # still simply paid


async def test_an_unpaid_booking_cannot_be_refunded(freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=NOW + 48 * H)
    booking = await make_booking(party, await make_user(), status=BookingStatus.pending_payment)
    async with SessionLocal() as s:
        with pytest.raises(ApiError) as e:
            await refund_booking(s, booking.id, RefundReason.guest_cancel, FakeGateway())
    assert e.value.code == "not_paid" and await refunds_of(booking) == []
    async with SessionLocal() as s:  # an order that was created but never captured is also unpaid
        s.add(
            Payment(
                booking_id=booking.id, gateway="mock", gateway_order_id="o_open", amount_paise=100
            )
        )
        await s.commit()
        with pytest.raises(ApiError):
            await refund_booking(s, booking.id, RefundReason.admin, FakeGateway())


async def test_if_the_gateway_refuses_nothing_is_recorded(freeze_time):
    _, booking = await paid_booking(freeze_time)
    async with SessionLocal() as s:
        with pytest.raises(ApiError) as e:
            await refund_booking(
                s, booking.id, RefundReason.guest_cancel, FakeGateway(status="failed")
            )
        assert e.value.status_code == 502 and e.value.code == "refund_failed"
        await s.rollback()  # what the request does when an error escapes
    assert await refunds_of(booking) == []
    assert (await payment_of(booking)).status == PaymentStatus.captured


async def test_an_unknown_booking_is_a_404(freeze_time):
    import uuid

    async with SessionLocal() as s:
        with pytest.raises(ApiError) as e:
            await refund_booking(s, uuid.uuid4(), RefundReason.admin, FakeGateway())
    assert e.value.status_code == 404


# ---------- preview and the admin bulk refund ----------


async def test_preview_matches_what_the_refund_will_be(freeze_time):
    _, booking = await paid_booking(freeze_time, ahead=30 * H, policy=F)
    async with SessionLocal() as s:
        guest = await refund_preview(s, booking.id)
        host = await refund_preview(s, booking.id, "host")
    assert (
        guest.ticket_refund_paise,
        guest.fee_refund_paise,
        guest.percent,
        guest.total_paise,
    ) == (50000, 0, 100, 50000)
    assert (host.total_paise, host.percent) == (52500, 100)
    gw = FakeGateway()
    async with SessionLocal() as s:
        out = await refund_booking(s, booking.id, RefundReason.guest_cancel, gw)
    assert out.amount_paise == guest.total_paise


async def test_preview_of_an_unpaid_booking_is_zero(freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=NOW + 48 * H)
    booking = await make_booking(party, await make_user(), status=BookingStatus.pending_payment)
    async with SessionLocal() as s:
        p = await refund_preview(s, booking.id)
    assert (p.total_paise, p.percent) == (0, 0)


async def test_refund_all_for_party_refunds_paid_bookings_once(freeze_time):
    party, first = await paid_booking(freeze_time, policy=S, ticket=30000, fee=1500)
    unpaid = await make_booking(party, await make_user(), status=BookingStatus.pending_payment)
    gw = FakeGateway()
    async with SessionLocal() as s:
        out = await refund_all_for_party(s, party.id, gw)
        await s.commit()
    assert [r.amount_paise for r in out] == [
        31500
    ]  # strict policy, but an admin refund is complete
    async with SessionLocal() as s:
        again = await refund_all_for_party(s, party.id, gw)
        await s.commit()
    assert again == [] and len(gw.calls) == 1  # fully refunded already: nothing left to do
    assert await refunds_of(unpaid) == []
