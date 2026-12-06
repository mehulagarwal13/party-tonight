"""The money ledger: posting is idempotent and append-only, and the books reconcile to zero."""

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy import func, select, update
from test_payouts import DUE, END, START, ended_party, run

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.dispute import Dispute
from app.models.enums import (
    BookingStatus,
    DisputeStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    RefundReason,
    RefundStatus,
)
from app.models.ledger import LedgerEntry
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.refund import Refund
from app.services import ledger
from app.services import settings as platform_settings


async def sale(
    party, *, status=BookingStatus.completed, fee=2500, bps=500, topup=0,
    refund_ticket=0, refund_fee=0, lost=0,
):  # fmt: skip
    """A booking at 500 rupees with its captured payment. `topup` is a discount we fund."""
    ticket = 50000 - topup
    b = await make_booking(party, await make_user(), status=status, commission_bps=bps)
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        row.amount_paise, row.fee_paise = ticket, fee  # type: ignore[union-attr]
        row.discount_paise = row.platform_credit_paise = topup  # type: ignore[union-attr]
        if status in (BookingStatus.completed, BookingStatus.checked_in):
            row.checked_in_at = START  # type: ignore[union-attr]
        refunded = refund_ticket + refund_fee
        paid = Payment(
            booking_id=b.id, gateway="mock", gateway_order_id=f"o_{b.id}",
            gateway_payment_id=f"p_{b.id}", amount_paise=ticket + fee,
            status=PaymentStatus.captured if not refunded else (
                PaymentStatus.refunded if refunded >= ticket + fee else PaymentStatus.partially_refunded
            ),
        )  # fmt: skip
        s.add(paid)
        await s.flush()
        if refunded:
            s.add(
                Refund(
                    booking_id=b.id,
                    payment_id=paid.id,
                    reason=RefundReason.guest_cancel,
                    ticket_paise=refund_ticket,
                    fee_paise=refund_fee,
                    amount_paise=refunded,
                    status=RefundStatus.processed,
                )  # fmt: skip
            )
        if lost:
            s.add(
                Dispute(
                    booking_id=b.id,
                    payment_id=paid.id,
                    amount_paise=lost,
                    status=DisputeStatus.lost,
                )  # fmt: skip
            )
        await s.commit()
    return b


async def books():
    """Post everything missing, then return (balances, reconciliation)."""
    async with SessionLocal() as s:
        await ledger.post_missing(s)
        await s.commit()
    async with SessionLocal() as s:
        return await ledger.balances(s), await ledger.reconcile(s)


async def test_every_posted_source_balances_to_zero_and_posting_twice_adds_nothing():
    party = await ended_party(await make_user())
    await sale(party)
    await sale(party, topup=5000)
    await run(DUE)
    async with SessionLocal() as s:
        first = await ledger.post_missing(s)
        await s.commit()
    assert first == 2 + 1  # two payments, one payout release
    async with SessionLocal() as s:
        assert await ledger.post_missing(s) == 0
        await s.commit()
        sums = (
            await s.execute(
                select(LedgerEntry.source_type, LedgerEntry.source_id, func.sum(LedgerEntry.amount_paise))
                .group_by(LedgerEntry.source_type, LedgerEntry.source_id)
            )
        ).all()  # fmt: skip
        assert sums and all(total == 0 for *_, total in sums)


async def test_a_second_post_of_the_same_source_is_stopped_by_the_database():
    party = await ended_party(await make_user())
    await sale(party)
    async with SessionLocal() as s:
        await ledger.post_missing(s)
        await s.commit()
    async with SessionLocal() as s:
        pay = (await s.scalars(select(Payment))).one()
        assert await ledger._post(s, "payment", pay.id, ledger._payment(pay)) == 0
        await s.commit()
        assert await s.scalar(select(func.count()).select_from(LedgerEntry)) == 2


async def test_the_ledger_is_append_only():
    party = await ended_party(await make_user())
    await sale(party)
    await books()
    async with SessionLocal() as s:
        entry = (await s.scalars(select(LedgerEntry))).first()
        entry.amount_paise += 1  # type: ignore[union-attr]
        with pytest.raises(RuntimeError, match="append-only"):
            await s.flush()
    async with SessionLocal() as s:
        entry = (await s.scalars(select(LedgerEntry))).first()
        await s.delete(entry)
        with pytest.raises(RuntimeError, match="append-only"):
            await s.flush()


async def test_a_payment_not_yet_posted_shows_as_a_difference_until_it_is():
    party = await ended_party(await make_user())
    await sale(party)
    async with SessionLocal() as s:
        assert (await ledger.reconcile(s)).difference_paise == 52500  # nothing posted yet
    _, rec = await books()
    assert rec.difference_paise == 0 and rec.ok


async def test_money_still_in_escrow_before_the_party_is_released():
    party = await ended_party(await make_user())
    await sale(party)
    bal, rec = await books()
    assert (bal["gateway_in"], bal["escrow"], bal["host_payable"]) == (-52500, 52500, 0)
    assert rec.ok


async def test_partial_refunds_promo_topups_and_a_fully_refunded_booking_reconcile_to_zero():
    party = await ended_party(await make_user())
    await sale(party)  # 52500 paid: host 47500, ours 5000
    await sale(party, topup=5000)  # 47500 paid: host 42750 + 5000 we fund, ours 4750
    await sale(  # cancelled, 250 back: host keeps 250 less 5% = 237.50, we keep the fee and 12.50
        party, status=BookingStatus.cancelled_by_guest, refund_ticket=25000
    )
    await sale(party, status=BookingStatus.refunded, refund_ticket=50000, refund_fee=2500)
    assert (await run(DUE))["released"] == 1
    bal, rec = await books()
    assert rec.difference_paise == 0
    assert bal["gateway_in"] == -(52500 + 47500 + 52500 + 52500)
    assert bal["refunds_out"] == 25000 + 52500
    assert bal["host_payable"] == 47500 + 47750 + 23750  # what the payout says
    assert bal["escrow"] == 0
    assert bal["platform_revenue"] == 5000 + 4750 + 3750
    assert bal["platform_promo"] == -5000


async def test_a_party_where_only_the_platform_fee_is_left_still_books_our_revenue():
    """Guest cancels with a full ticket refund: the fee is never refunded, so it is ours."""
    party = await ended_party(await make_user())
    await sale(party, status=BookingStatus.cancelled_by_guest, refund_ticket=50000)
    await run(DUE)
    bal, rec = await books()
    assert (bal["platform_revenue"], bal["escrow"], bal["host_payable"]) == (2500, 0, 0)
    assert rec.ok


async def test_a_lost_chargeback_is_money_taken_back_and_the_host_is_not_paid_for_it():
    party = await ended_party(await make_user())
    await sale(party)
    await sale(party, lost=52500)
    await run(DUE)
    bal, rec = await books()
    assert rec.ok and bal["chargebacks_out"] == 52500
    assert bal["host_payable"] == 47500 and bal["platform_revenue"] == 5000


async def test_an_open_dispute_keeps_everything_in_escrow_and_still_reconciles():
    party = await ended_party(await make_user())
    b = await sale(party)
    async with SessionLocal() as s:
        pay = (await s.scalars(select(Payment))).one()
        s.add(Dispute(booking_id=b.id, payment_id=pay.id, amount_paise=52500))
        await s.commit()
    assert (await run(DUE))["paused"] == 1
    bal, rec = await books()
    assert rec.ok and bal["escrow"] == 52500 and bal["host_payable"] == 0


async def test_a_free_party_leaves_the_ledger_empty():
    host = await make_user()
    free = await make_party(
        host, status=PartyStatus.completed, start_at=START, end_at=END, tiers=[("Free", 0, 20, 0)]
    )
    await make_booking(free, await make_user(), status=BookingStatus.completed)
    await run(DUE)
    bal, rec = await books()
    assert set(bal.values()) == {0} and rec.ok


async def test_sending_a_payout_moves_it_out_and_tds_is_withheld_in_integer_paise():
    async with SessionLocal() as s:
        await platform_settings.set_int(s, "tds_bps", 100)  # 1%
        await s.commit()
    party = await ended_party(await make_user())
    await sale(party)  # host net 47500: 1% = 475
    await run(DUE)
    async with SessionLocal() as s:
        payout = (await s.scalars(select(Payout))).one()
        assert (payout.amount_paise, payout.tds_paise) == (47500, 475)
        await s.execute(update(Payout).values(status=PayoutStatus.paid))
        await s.commit()
    bal, rec = await books()
    assert (bal["gateway_out"], bal["tds_withheld"], bal["host_payable"]) == (47025, 475, 0)
    assert rec.ok
