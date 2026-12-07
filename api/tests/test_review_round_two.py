"""Regression tests for the second review: refunds, puppet check-ins, rejected pulled parties,
isolated failures, griefing and laundering."""

import uuid
from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import PASSWORD, auth, make_user
from sqlalchemy import select, update
from test_money_loopholes import FakeGateway, event, pay
from test_payouts import DUE, END, START, ended_party
from test_payouts import run as run_payouts

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    ProfileStatus,
    RefundReason,
    ReportCategory,
    Role,
)
from app.models.party import Party
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.refund import Refund
from app.models.review import Report
from app.services.host_trust import trusted_hosts
from app.services.payments import handle_event

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
START_LATER = NOW + timedelta(days=5)
BASE = "/api/v1"


# ---------- F1: a refunded duplicate never hides the real payment ----------


async def test_after_a_duplicate_charge_the_guest_still_gets_the_real_refund(
    client, freeze_time, monkeypatch
):
    freeze_time(NOW)
    gateway = FakeGateway()
    monkeypatch.setattr("app.services.refunds.get_gateway", lambda: gateway)
    party = await make_party(
        await make_user(), start_at=START_LATER, tiers=[("Regular", 50000, 5, 1)]
    )
    guest = await make_user()
    booking = await make_booking(party, guest)
    async with SessionLocal() as s:  # the failed first attempt is older than the real payment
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
    await pay(booking, ref="real")
    async with SessionLocal() as s:  # the old order is then reported paid: a duplicate charge
        await handle_event(s, event("payment.captured", "o_old", 52500, "late", "pay_dup"))
        await s.commit()
    assert [r[0] for r in gateway.refunds] == ["pay_dup"]
    r = await client.post(f"{BASE}/me/bookings/{booking.id}/cancel", headers=auth(guest))
    assert r.status_code == 200
    assert [x[0] for x in gateway.refunds] == ["pay_dup", "p_real"]  # the real one refunded too
    async with SessionLocal() as s:
        mine = (
            await s.scalars(select(Refund).where(Refund.reason == RefundReason.guest_cancel))
        ).one()
        assert mine.ticket_paise == 50000  # 5 days ahead: all of the ticket
        dup = (await s.scalars(select(Refund).where(Refund.reason == RefundReason.duplicate))).one()
        assert dup.amount_paise == 52500


# ---------- F2: puppet check-ins ----------


async def test_a_payout_needs_at_least_half_the_sold_seats_to_have_come():
    host = await make_user()
    party = await ended_party(host)
    from test_payouts import paid

    for came in (True, False, False):  # three seats sold, one person came
        b = await paid(party, BookingStatus.completed)
        if not came:
            async with SessionLocal() as s:
                (await s.get(Booking, b.id)).checked_in_at = None  # type: ignore[union-attr]
                await s.commit()
    assert (await run_payouts(DUE))["held"] == 1  # one of three is under half
    async with SessionLocal() as s:
        two = (await s.scalars(select(Booking).where(Booking.checked_in_at.is_(None)))).all()
        two[0].checked_in_at = START  # a second came: two of three
        await s.commit()
    assert (await run_payouts(DUE + timedelta(hours=1)))["released"] == 1


async def test_free_tickets_and_the_hosts_own_never_earn_trust():
    host = await make_user()
    for _ in range(3):
        party = await make_party(
            host, status=PartyStatus.completed, start_at=START, end_at=END,
            tiers=[("Free", 0, 20, 0)],
        )  # fmt: skip
        for _ in range(3):
            await make_booking(
                party, await make_user(), status=BookingStatus.completed, checked_in_at=START
            )
        async with SessionLocal() as s:
            await s.execute(
                update(Booking).where(Booking.party_id == party.id).values(amount_paise=0)
            )
            await s.commit()
    async with SessionLocal() as s:
        assert host.id not in await trusted_hosts(s, [host.id])


async def test_the_party_being_paid_cannot_vouch_for_its_own_payout():
    from test_payouts import paid

    host = await make_user()
    await completed_party_paid(host)  # one genuine earlier party
    mine = await ended_party(host)
    for _ in range(3):
        await paid(mine, BookingStatus.completed)
    async with SessionLocal() as s:  # with itself counted the host would look trusted
        assert host.id in await trusted_hosts(s, [host.id])
        assert host.id not in await trusted_hosts(s, [host.id], ignoring=mine.id)
    from app.services.host_trust import PAYOUT_DELAY_TRUSTED

    assert (await run_payouts(END + PAYOUT_DELAY_TRUSTED))["released"] == 0  # still new: 72 h
    assert (await run_payouts(DUE))["released"] == 1


async def completed_party_paid(host):
    """A finished party with three paying guests checked in (counts as one trust credit)."""
    from test_payouts import paid

    party = await ended_party(host)
    for _ in range(3):
        await paid(party, BookingStatus.completed)
    async with SessionLocal() as s:  # already paid out long ago
        s.add(
            Payout(
                party_id=party.id, host_id=host.id, amount_paise=0,
                status=PayoutStatus.released, release_after=END,
            )
        )  # fmt: skip
        await s.commit()
    return party


# ---------- F3: rejecting a pulled party refunds its guests ----------


async def test_rejecting_a_pulled_party_with_guests_refunds_them(client, freeze_time):
    freeze_time(NOW)
    boss = await make_user(role=Role.admin)
    party = await make_party(
        await make_user(), start_at=START_LATER, tiers=[("Regular", 50000, 5, 1)]
    )
    booking = await make_booking(party, await make_user())
    await pay(booking)
    async with SessionLocal() as s:
        p = await s.get(Party, party.id)
        p.status, p.published_at = PartyStatus.in_review, NOW  # type: ignore[union-attr]
        await s.commit()
    r = await client.post(
        f"{BASE}/admin/parties/{party.id}/reject",
        headers=auth(boss),
        json={"reason": "Looked fake"},
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).status == BookingStatus.cancelled_by_host  # type: ignore[union-attr]
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.refunded
        assert (await s.get(Party, party.id)).status == PartyStatus.cancelled  # type: ignore[union-attr]


async def test_rejecting_a_pulled_party_refunds_the_rest_to_guests_who_had_cancelled(
    client, freeze_time
):
    """Regression: with no active booking left, a rejected party kept the part guests had lost."""
    from app.models.enums import CancellationPolicy

    freeze_time(NOW)
    boss = await make_user(role=Role.admin)
    party = await make_party(
        await make_user(), start_at=START_LATER, tiers=[("Regular", 50000, 5, 1)],
        cancellation_policy=CancellationPolicy.strict,
    )  # fmt: skip
    guest = await make_user()
    booking = await make_booking(party, guest)
    await pay(booking)
    r = await client.post(f"{BASE}/me/bookings/{booking.id}/cancel", headers=auth(guest))
    assert r.status_code == 200, r.text
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payment.status))).one() != PaymentStatus.refunded
        p = await s.get(Party, party.id)
        p.status = PartyStatus.in_review  # type: ignore[union-attr]
        await s.commit()
    r = await client.post(
        f"{BASE}/admin/parties/{party.id}/reject",
        headers=auth(boss),
        json={"reason": "Looked fake"},
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.refunded


# ---------- F4: one failing refund blocks nothing else ----------


async def test_a_stuck_refund_does_not_stop_other_parties_completing(freeze_time, monkeypatch):
    from app.services import host_cancel
    from app.workers import party_lifecycle

    freeze_time(NOW)
    stuck_host = await make_user()
    stuck = await make_party(
        stuck_host, start_at=NOW - timedelta(hours=1), end_at=NOW + timedelta(hours=1)
    )
    async with SessionLocal() as s:
        p = await s.get(Party, stuck.id)
        p.status, p.published_at = PartyStatus.in_review, NOW - timedelta(days=1)  # type: ignore[union-attr]
        await s.commit()
    finished = await make_party(
        await make_user(), start_at=NOW - timedelta(hours=6), end_at=NOW - timedelta(hours=1)
    )

    async def failing(session, party, reason):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(host_cancel, "cancel_all_bookings", failing)
    await party_lifecycle.run()  # must not raise
    async with SessionLocal() as s:
        assert (await s.get(Party, finished.id)).status == PartyStatus.completed  # type: ignore[union-attr]
        assert (await s.get(Party, stuck.id)).status == PartyStatus.in_review  # type: ignore[union-attr]


async def test_a_suspension_stands_even_when_a_refund_fails_and_the_job_finishes_the_clean_up(
    client, freeze_time, monkeypatch
):
    from app.services import host_cancel
    from app.workers import party_lifecycle

    freeze_time(NOW)
    boss, host = await make_user(role=Role.admin), await make_user()
    party = await make_party(host, start_at=START_LATER, tiers=[("Regular", 50000, 5, 1)])
    booking = await make_booking(party, await make_user())
    await pay(booking)
    real = host_cancel.cancel_all_bookings

    async def failing(session, party, reason):
        raise RuntimeError("gateway down")

    from app.core.errors import ApiError

    async def failing_api(session, party, reason):
        raise ApiError(502, "refund_failed", "down")

    monkeypatch.setattr(host_cancel, "cancel_all_bookings", failing_api)
    r = await client.post(
        f"{BASE}/admin/users/{host.id}/suspend", headers=auth(boss), json={"reason": "Fraud ring"}
    )
    assert r.status_code == 204
    async with SessionLocal() as s:
        assert (await s.get(Profile, host.id)).status == ProfileStatus.suspended  # type: ignore[union-attr]
        assert (await s.get(Party, party.id)).status == PartyStatus.live  # type: ignore[union-attr]
    monkeypatch.setattr(host_cancel, "cancel_all_bookings", real)  # the gateway is back
    await party_lifecycle.cancel_parties_of_suspended_hosts(NOW)
    async with SessionLocal() as s:
        assert (await s.get(Party, party.id)).status == PartyStatus.cancelled  # type: ignore[union-attr]
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.refunded


# ---------- F6/F7/F8/F10 ----------


async def test_a_cancelled_or_refunded_guest_cannot_file_a_report(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(await make_user(), start_at=START_LATER)
    for status in (BookingStatus.cancelled_by_guest, BookingStatus.refunded):
        guest = await make_user()
        await make_booking(party, guest, status=status)
        r = await client.post(
            f"{BASE}/reports", headers=auth(guest),
            json={"party_id": str(party.id), "category": ReportCategory.other.value, "details": "x"},
        )  # fmt: skip
        assert r.status_code == 403


async def test_deleting_an_account_does_not_wipe_strikes_or_complaints(client):
    striked = await make_user(strikes=1)
    r = await client.post(f"{BASE}/me/delete", headers=auth(striked), json={"password": PASSWORD})
    assert r.status_code == 409 and r.json()["code"] == "cannot_delete_yet"
    accused, reporter = await make_user(), await make_user()
    async with SessionLocal() as s:
        s.add(
            Report(
                reporter_id=reporter.id, subject_id=accused.id, category=ReportCategory.harassment
            )
        )
        await s.commit()
    r = await client.post(f"{BASE}/me/delete", headers=auth(accused), json={"password": PASSWORD})
    assert r.status_code == 409 and r.json()["code"] == "cannot_delete_yet"


async def test_a_puppet_booking_does_not_stop_a_new_hosts_listing_being_reviewed_again(client):
    from test_fraud_controls import approved_listing
    from test_listing_rules import patch

    host = await make_user()
    pid = await approved_listing(client, host)
    async with SessionLocal() as s:
        party = await s.get(Party, uuid.UUID(pid))
    await make_booking(party, await make_user(), status=BookingStatus.pending_payment)  # type: ignore[arg-type]
    r = await patch(client, host, pid, description="q" * 120)
    assert r.status_code == 200 and r.json()["status"] == "in_review"


async def test_releasing_a_held_payout_pays_what_is_owed_now(client, freeze_time):
    from test_payouts import paid

    boss = await make_user(role=Role.admin)
    party = await ended_party(await make_user())
    for _ in range(2):
        b = await paid(party, BookingStatus.completed)
        async with SessionLocal() as s:
            (await s.get(Booking, b.id)).checked_in_at = None  # type: ignore[union-attr]
            await s.commit()
    await run_payouts(DUE)
    async with SessionLocal() as s:
        payout = (await s.scalars(select(Payout))).one()
        assert payout.status == PayoutStatus.held and payout.amount_paise > 0
    await client.post(
        f"{BASE}/admin/parties/{party.id}/refund-all",
        headers=auth(boss),
        json={"reason": "Never held"},
    )
    r = await client.post(
        f"{BASE}/admin/payouts/{payout.id}/release",
        headers=auth(boss),
        json={"reason": "Checked it"},
    )
    assert r.status_code == 204
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payout.amount_paise))).one() == 0  # not the stale amount
