"""Regression tests for loopholes found in review: state and money handling in odd orders."""

from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.models.booking import Booking, Waitlist
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    ProfileStatus,
    ReportCategory,
    Role,
    WaitlistStatus,
)
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.refund import Refund
from app.services import bookings
from app.services.payments import handle_event, start_payment

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
START = NOW + timedelta(days=3)
BASE = "/api/v1"


async def pay(booking, amount=52500, status=PaymentStatus.captured, ref=None):
    async with SessionLocal() as s:
        b = await s.get(Booking, booking.id)
        b.fee_paise = 2500  # type: ignore[union-attr]
        s.add(
            Payment(
                booking_id=booking.id,
                gateway="mock",
                gateway_order_id=f"o_{ref or booking.id}",
                gateway_payment_id=f"p_{ref or booking.id}",
                status=status,
                amount_paise=amount,
            )  # fmt: skip
        )
        await s.commit()


async def one_seat_party(host):
    return await make_party(host, start_at=START, tiers=[("Regular", 50000, 1, 1)])


# ---------- a cancelled party never makes or keeps a waitlist offer ----------


async def test_host_cancel_does_not_hand_the_freed_seat_to_the_waitlist(client, freeze_time):
    freeze_time(NOW)
    host, a, b = await make_user(), await make_user(), await make_user()
    party = await one_seat_party(host)
    paid = await make_booking(party, a)
    await pay(paid)
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()
        s.add(Waitlist(party_id=party.id, tier_id=tier.id, guest_id=b.id))
        await s.commit()
    r = await client.post(
        f"{BASE}/host/parties/{party.id}/cancel", headers=auth(host), json={"reason": "Sick today"}
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        assert (await s.scalars(select(Booking).where(Booking.guest_id == b.id))).all() == []
        assert (await s.scalars(select(Waitlist.status))).one() == WaitlistStatus.expired
        assert (await s.scalars(select(TicketTier.held))).one() == 0


async def test_a_payment_for_a_cancelled_party_is_refused_and_refunded(client, freeze_time):
    freeze_time(NOW)
    party = await one_seat_party(await make_user())
    guest = await make_user()
    booking = await make_booking(
        party,
        guest,
        status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=5),
    )
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).status = PartyStatus.cancelled  # type: ignore[union-attr]
        await s.commit()
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        try:
            await start_payment(s, row)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001
            assert getattr(exc, "code", "") == "party_closed"
        else:
            raise AssertionError("payment should be refused")
        try:
            await bookings.confirm_booking(s, booking.id)
        except Exception as exc:  # noqa: BLE001
            assert getattr(exc, "code", "") == "not_confirmable"
        else:
            raise AssertionError("confirm should be refused")


# ---------- a paid-after-failed order is not lost ----------


class FakeGateway:
    def __init__(self):
        self.refunds = []

    async def refund(self, *, payment_id, amount_paise, idempotency_key):
        from app.adapters.payments import GatewayRefund

        self.refunds.append((payment_id, amount_paise, idempotency_key))
        return GatewayRefund(refund_id=f"r_{idempotency_key}", status="processed")


def event(kind, order, amount, eid, payment_id="pay_1"):
    from app.adapters.payments import GatewayEvent

    return GatewayEvent(
        event_id=eid, type=kind, order_id=order, payment_id=payment_id, amount_paise=amount
    )


async def test_a_capture_after_a_failed_attempt_still_confirms_the_booking(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=START, tiers=[("Regular", 50000, 5, 0)])
    booking = await make_booking(
        party, await make_user(), status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=5),
    )  # fmt: skip
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        row.fee_paise = 2500  # type: ignore[union-attr]
        (await s.scalars(select(TicketTier))).one().held = 1
        order = await start_payment(s, row)  # type: ignore[arg-type]
        await handle_event(s, event("payment.failed", order.order_id, 52500, "e1"))
        await handle_event(s, event("payment.captured", order.order_id, 52500, "e2"))
        await s.commit()
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).status == BookingStatus.confirmed  # type: ignore[union-attr]
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.captured


async def test_a_second_charge_for_a_paid_booking_is_refunded_in_full(
    client, freeze_time, monkeypatch
):
    freeze_time(NOW)
    gateway = FakeGateway()
    monkeypatch.setattr("app.services.refunds.get_gateway", lambda: gateway)
    party = await make_party(await make_user(), start_at=START, tiers=[("Regular", 50000, 5, 1)])
    booking = await make_booking(party, await make_user())
    await pay(booking, ref="first")
    async with SessionLocal() as s:  # an older order, paid late
        s.add(
            Payment(
                booking_id=booking.id,
                gateway="mock",
                gateway_order_id="o_old",
                gateway_payment_id=None,
                status=PaymentStatus.failed,
                amount_paise=52500,
            )  # fmt: skip
        )
        await s.commit()
    async with SessionLocal() as s:
        await handle_event(s, event("payment.captured", "o_old", 52500, "late", "pay_late"))
        await s.commit()
    assert gateway.refunds == [("pay_late", 52500, gateway.refunds[0][2])]
    async with SessionLocal() as s:
        statuses = sorted((await s.scalars(select(Payment.status))).all())
        assert statuses == [PaymentStatus.captured, PaymentStatus.refunded]
        refund = (await s.scalars(select(Refund))).one()
        assert refund.ticket_paise == 0 and refund.amount_paise == 52500  # host's money untouched
        assert (await s.get(Booking, booking.id)).status == BookingStatus.confirmed  # type: ignore[union-attr]


async def test_a_late_charge_after_an_admin_refund_is_refunded_too(freeze_time, monkeypatch):
    """Regression: the earlier payment was already refunded, so the late one was kept."""
    from app.services import admin_ops

    freeze_time(NOW)
    gateway = FakeGateway()
    monkeypatch.setattr("app.services.refunds.get_gateway", lambda: gateway)
    party = await make_party(await make_user(), start_at=START, tiers=[("Regular", 50000, 5, 1)])
    booking = await make_booking(party, await make_user())
    await pay(booking, ref="first")
    async with SessionLocal() as s:
        s.add(
            Payment(
                booking_id=booking.id, gateway="mock", gateway_order_id="o_old",
                gateway_payment_id=None, status=PaymentStatus.failed, amount_paise=52500,
            )
        )  # fmt: skip
        await s.commit()
    admin = await make_user(role=Role.admin)
    async with SessionLocal() as s:
        await admin_ops.refund_booking_as_admin(s, admin.id, booking.id, "Guest asked")
        await s.commit()
    async with SessionLocal() as s:
        await handle_event(s, event("payment.captured", "o_old", 52500, "late", "pay_late"))
        await s.commit()
    assert [r[0] for r in gateway.refunds][-1] == "pay_late"
    async with SessionLocal() as s:
        assert set((await s.scalars(select(Payment.status))).all()) == {PaymentStatus.refunded}


# ---------- reports cannot be gamed for free ----------


async def report(client, user, party, category=ReportCategory.fake_listing):
    return await client.post(
        f"{BASE}/reports",
        headers=auth(user),
        json={"party_id": str(party.id), "category": category.value, "details": "x"},
    )


async def test_free_or_cancelled_bookings_cannot_pull_a_party(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=START, tiers=[("Regular", 50000, 20, 0)])
    a, b = await make_user(), await make_user()
    await make_booking(party, a, status=BookingStatus.cancelled_by_guest)
    await make_booking(party, b, status=BookingStatus.refunded)
    await report(client, a, party)
    await report(client, b, party)
    async with SessionLocal() as s:
        assert (await s.get(Party, party.id)).status == PartyStatus.live  # type: ignore[union-attr]
    free = await make_party(await make_user(), start_at=START, tiers=[("Free", 0, 20, 0)])
    c, d = await make_user(), await make_user()
    for g in (c, d):
        await make_booking(free, g)
        async with SessionLocal() as s:
            await s.execute(update(Booking).where(Booking.guest_id == g.id).values(amount_paise=0))
            await s.commit()
        await report(client, g, free)
    async with SessionLocal() as s:
        assert (await s.get(Party, free.id)).status == PartyStatus.live  # type: ignore[union-attr]


async def test_a_pulled_party_nobody_reviewed_is_cancelled_and_refunded_at_start(freeze_time):
    from app.workers.party_lifecycle import cancel_unreviewed_pulled_parties

    freeze_time(NOW)
    host, guest = await make_user(), await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(hours=1), tiers=[("Regular", 50000, 5, 1)]
    )
    booking = await make_booking(party, guest)
    await pay(booking)
    async with SessionLocal() as s:
        p = await s.get(Party, party.id)
        p.status, p.published_at = PartyStatus.in_review, NOW - timedelta(days=1)  # type: ignore[union-attr]
        await s.commit()
    assert await cancel_unreviewed_pulled_parties(NOW) == 0  # not started yet
    assert await cancel_unreviewed_pulled_parties(NOW + timedelta(hours=2)) == 1
    async with SessionLocal() as s:
        assert (await s.get(Party, party.id)).status == PartyStatus.cancelled  # type: ignore[union-attr]
        assert (await s.get(Booking, booking.id)).status == BookingStatus.cancelled_by_host  # type: ignore[union-attr]
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.refunded


# ---------- approving or offering after the party ----------


async def test_a_request_cannot_be_approved_after_the_party_is_over(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(
        host, start_at=NOW - timedelta(hours=5), end_at=NOW - timedelta(hours=1)
    )
    req = await make_booking(party, await make_user(), status=BookingStatus.requested)
    async with SessionLocal() as s:
        try:
            await bookings.approve_request(s, req.id, host.id)
        except Exception as exc:  # noqa: BLE001
            assert getattr(exc, "status_code", 0) == 404
        else:
            raise AssertionError("approval should be refused")


async def test_a_waitlist_offer_is_not_made_after_the_party_ends(freeze_time):
    freeze_time(NOW)
    party = await make_party(
        await make_user(), start_at=NOW - timedelta(hours=5), end_at=NOW - timedelta(hours=1),
        tiers=[("Regular", 50000, 1, 0)],
    )  # fmt: skip
    waiting = await make_user()
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier))).one()
        s.add(Waitlist(party_id=party.id, tier_id=tier.id, guest_id=waiting.id))
        await s.commit()
        assert await bookings.offer_next(s, tier.id) == []


# ---------- suspended hosts are not paid ----------


async def test_a_suspended_hosts_payout_is_paused_until_they_are_reinstated():
    from test_payouts import DUE, ended_party, paid
    from test_payouts import run as run_payouts

    host = await make_user()
    party = await ended_party(host)
    await paid(party)
    async with SessionLocal() as s:
        (await s.get(Profile, host.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        await s.commit()
    assert await run_payouts(DUE) == {"released": 0, "paused": 1, "held": 0}
    async with SessionLocal() as s:
        (await s.get(Profile, host.id)).status = ProfileStatus.active  # type: ignore[union-attr]
        await s.commit()
    assert await run_payouts(DUE + timedelta(hours=1)) == {"released": 1, "paused": 0, "held": 0}
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payout.status))).one() == PayoutStatus.released


# ---------- admin refunds ----------


async def test_refund_all_marks_bookings_refunded_and_frees_their_seats(client, freeze_time):
    freeze_time(NOW)
    boss = await make_user(role=Role.admin)
    party = await make_party(await make_user(), start_at=START, tiers=[("Regular", 50000, 5, 2)])
    made = [await make_booking(party, await make_user()) for _ in range(2)]
    for b in made:
        await pay(b)
    r = await client.post(
        f"{BASE}/admin/parties/{party.id}/refund-all",
        headers=auth(boss),
        json={"reason": "Never held"},
    )
    assert r.json()["bookings_refunded"] == 2
    async with SessionLocal() as s:
        assert set((await s.scalars(select(Booking.status))).all()) == {BookingStatus.refunded}
        assert (await s.scalars(select(TicketTier.sold))).one() == 0


async def test_a_guest_who_took_a_part_refund_gets_the_rest_when_the_host_cancels(
    client, freeze_time
):
    from app.models.enums import RefundReason

    freeze_time(NOW)
    host = await make_user()
    party = await make_party(host, start_at=START, tiers=[("Regular", 50000, 5, 0)])
    booking = await make_booking(party, await make_user(), status=BookingStatus.cancelled_by_guest)
    await pay(booking)
    async with SessionLocal() as s:  # the guest got half the ticket back earlier
        s.add(
            Refund(
                booking_id=booking.id,
                payment_id=(await s.scalars(select(Payment.id))).one(),
                reason=RefundReason.guest_cancel,
                ticket_paise=25000,
                fee_paise=0,
                amount_paise=25000,
                status="processed",
            )  # fmt: skip
        )
        p = (await s.scalars(select(Payment))).one()
        p.status = PaymentStatus.partially_refunded
        await s.commit()
    other = await make_booking(party, await make_user())  # an active guest so the cancel has work
    await pay(other, ref="other")
    r = await client.post(
        f"{BASE}/host/parties/{party.id}/cancel", headers=auth(host), json={"reason": "Sick today"}
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        total = sum(
            (
                await s.scalars(select(Refund.amount_paise).where(Refund.booking_id == booking.id))
            ).all()
        )
        assert total == 52500  # everything came back: the half earlier plus the rest now


async def test_cancelling_an_offered_seat_frees_the_guests_waitlist_slot(freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=START, tiers=[("Regular", 50000, 1, 0)])
    guest = await make_user()
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier))).one()
        s.add(Waitlist(party_id=party.id, tier_id=tier.id, guest_id=guest.id))
        await s.commit()
        (offer,) = await bookings.offer_next(s, tier.id)
        await bookings.cancel_booking(s, offer.id, "guest")
        await s.commit()
    async with SessionLocal() as s:
        assert (await s.scalars(select(Waitlist.status))).one() == WaitlistStatus.expired
        tier = (await s.scalars(select(TicketTier))).one()
        s.add(
            Waitlist(party_id=party.id, tier_id=tier.id, guest_id=guest.id)
        )  # may rejoin the line
        await s.commit()
