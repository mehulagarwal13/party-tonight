from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    RefundReason,
    RefundStatus,
    ReportCategory,
    ReportStatus,
)
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.refund import Refund
from app.models.review import Report
from app.services.host_trust import PAYOUT_DELAY_NEW
from app.services.payouts import party_money, release_due_payouts

END = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
START = END - timedelta(hours=4)
DUE = END + PAYOUT_DELAY_NEW  # test hosts are new hosts


async def ended_party(host, **kw):
    return await make_party(
        host,
        status=PartyStatus.completed,
        start_at=START,
        end_at=END,
        tiers=[("Regular", 50000, 20, 0)],
        **kw,
    )


async def paid(party, status=BookingStatus.completed, *, quantity=1, bps=500, refunded_ticket=0):
    """A booking with a captured payment, optionally part-refunded."""
    b = await make_booking(
        party, await make_user(), status=status, quantity=quantity, commission_bps=bps
    )
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        row.amount_paise = 50000 * quantity  # type: ignore[union-attr]
        if status in (BookingStatus.completed, BookingStatus.checked_in):
            row.checked_in_at = START  # type: ignore[union-attr]
        pay = Payment(
            booking_id=b.id,
            gateway="mock",
            gateway_order_id=f"o_{b.id}",
            gateway_payment_id=f"p_{b.id}",
            status=PaymentStatus.captured,
            amount_paise=50000 * quantity,
        )
        s.add(pay)
        await s.flush()
        if refunded_ticket:
            s.add(
                Refund(
                    booking_id=b.id,
                    payment_id=pay.id,
                    reason=RefundReason.guest_cancel,
                    ticket_paise=refunded_ticket,
                    fee_paise=0,
                    amount_paise=refunded_ticket,
                    status=RefundStatus.processed,
                )
            )
        await s.commit()
    return b


async def run(now):
    async with SessionLocal() as s:
        out = await release_due_payouts(s, now)
        await s.commit()
    return out


async def payouts():
    async with SessionLocal() as s:
        return (await s.scalars(select(Payout))).all()


# ---------- timing ----------


async def test_nothing_is_paid_before_a_day_after_the_party_ends():
    party = await ended_party(await make_user())
    await paid(party)
    assert await run(DUE - timedelta(seconds=1)) == {"released": 0, "paused": 0, "held": 0}
    assert await payouts() == []


async def test_the_payout_is_released_exactly_a_day_after_the_end():
    host = await make_user()
    party = await ended_party(host)
    await paid(party, quantity=2)  # 100000, 5% commission: net 95000
    assert await run(DUE) == {"released": 1, "paused": 0, "held": 0}
    (p,) = await payouts()
    assert (p.party_id, p.host_id, p.amount_paise, p.status, p.released_at) == (
        party.id,
        host.id,
        95000,
        PayoutStatus.released,
        DUE,
    )


async def test_running_the_job_again_changes_nothing():
    party = await ended_party(await make_user())
    await paid(party)
    await run(DUE)
    (first,) = await payouts()
    assert await run(DUE + timedelta(days=3)) == {"released": 0, "paused": 0, "held": 0}
    (again,) = await payouts()
    assert again.id == first.id and again.released_at == DUE  # untouched, not re-released


async def test_only_completed_parties_are_paid_and_free_parties_pay_nothing():
    host = await make_user()
    live = await make_party(host, status=PartyStatus.live, start_at=START, end_at=END)
    await paid(live)
    cancelled = await make_party(host, status=PartyStatus.cancelled, start_at=START, end_at=END)
    await paid(cancelled, BookingStatus.cancelled_by_host)
    free = await make_party(
        host, status=PartyStatus.completed, start_at=START, end_at=END, tiers=[("Free", 0, 20, 0)]
    )
    await make_booking(free, await make_user(), status=BookingStatus.completed)
    assert await run(DUE + timedelta(days=1)) == {"released": 0, "paused": 0, "held": 0}
    assert await payouts() == []


# ---------- reports hold the money ----------


async def test_an_open_report_holds_the_payout_until_it_is_resolved():
    host, guest = await make_user(), await make_user()
    party = await ended_party(host)
    await paid(party)
    async with SessionLocal() as s:
        s.add(Report(reporter_id=guest.id, party_id=party.id, category=ReportCategory.safety))
        await s.commit()
    assert await run(DUE) == {"released": 0, "paused": 1, "held": 0}
    (p,) = await payouts()
    assert p.status == PayoutStatus.paused and p.amount_paise == 47500 and p.released_at is None
    assert await run(DUE + timedelta(hours=1)) == {
        "released": 0,
        "paused": 1,
        "held": 0,
    }  # still held, no duplicate row
    assert len(await payouts()) == 1
    async with SessionLocal() as s:
        for r in (await s.scalars(select(Report))).all():
            r.status = ReportStatus.resolved
        await s.commit()
    assert await run(DUE + timedelta(hours=2)) == {
        "released": 1,
        "paused": 0,
        "held": 0,
    }  # the next run releases it
    (p,) = await payouts()
    assert p.status == PayoutStatus.released and p.released_at == DUE + timedelta(hours=2)


async def test_a_report_on_another_party_does_not_hold_this_payout():
    host, guest = await make_user(), await make_user()
    mine, other = await ended_party(host), await ended_party(await make_user())
    await paid(mine)
    async with SessionLocal() as s:
        s.add(Report(reporter_id=guest.id, party_id=other.id, category=ReportCategory.other))
        await s.commit()
    assert (await run(DUE))["released"] == 1


# ---------- the money maths ----------


async def test_commission_is_taken_per_booking_at_its_own_rate():
    party = await ended_party(await make_user())
    await paid(party, bps=500)  # 50000 -> 47500
    await paid(party, bps=0)  # a launch-offer booking: 50000 -> 50000
    await paid(party, bps=1000)  # 50000 -> 45000
    async with SessionLocal() as s:
        m = (await party_money(s, [party.id]))[party.id]
    assert (m.seats, m.gross_paise, m.net_paise) == (3, 150000, 47500 + 50000 + 45000)


async def test_a_guest_who_cancelled_for_a_part_refund_still_pays_the_host_the_rest():
    party = await ended_party(await make_user())
    await paid(
        party, BookingStatus.cancelled_by_guest, refunded_ticket=25000
    )  # kept 25000, commission 1250
    await paid(party)  # 47500
    async with SessionLocal() as s:
        m = (await party_money(s, [party.id]))[party.id]
    assert (m.seats, m.gross_paise, m.net_paise) == (
        1,
        75000,
        23750 + 47500,
    )  # the cancelled guest holds no seat


async def test_cancelled_bookings_that_were_never_paid_or_were_fully_refunded_earn_nothing():
    party = await ended_party(await make_user())
    unpaid = await make_booking(
        party, await make_user(), status=BookingStatus.cancelled_by_guest, commission_bps=500
    )
    async with SessionLocal() as s:
        (await s.get(Booking, unpaid.id)).amount_paise = 50000  # type: ignore[union-attr]
        await s.commit()
    await paid(
        party, BookingStatus.cancelled_by_guest, refunded_ticket=50000
    )  # everything went back
    await paid(party, BookingStatus.cancelled_by_host, refunded_ticket=50000)
    for status in (
        BookingStatus.expired,
        BookingStatus.rejected,
        BookingStatus.requested,
        BookingStatus.pending_payment,
    ):
        await make_booking(party, await make_user(), status=status)
    async with SessionLocal() as s:
        m = (await party_money(s, [party.id])).get(party.id)
    assert m is None or (m.seats, m.gross_paise, m.net_paise) == (0, 0, 0)


async def test_the_dashboard_shows_exactly_what_the_payout_will_be(client):
    host = await make_user()
    party = await ended_party(host)
    await paid(party, quantity=2)
    await paid(party, BookingStatus.cancelled_by_guest, refunded_ticket=20000)
    await run(DUE)
    shown = (await client.get("/api/v1/host/dashboard", headers=auth(host))).json()["parties"][0]
    (p,) = await payouts()
    assert shown["expected_payout_paise"] == p.amount_paise == 95000 + (30000 - 1500)
