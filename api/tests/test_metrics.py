from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select, update
from test_payouts import DUE, ended_party, paid
from test_payouts import run as run_payouts

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PaymentStatus,
    RefundReason,
    RefundStatus,
    ReportCategory,
    Role,
)
from app.models.payment import Payment
from app.models.refund import Refund
from app.models.review import Report

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
BASE = "/api/v1/admin/metrics"


async def admin_headers():
    return auth(await make_user(role=Role.admin))


async def paid_booking(
    party, amount=50000, fee=2500, bps=500, status=BookingStatus.confirmed, at=None
):
    guest = await make_user()
    booking = await make_booking(party, guest, status=status, commission_bps=bps)
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        row.amount_paise, row.fee_paise = amount, fee  # type: ignore[union-attr]
        if at:
            row.created_at = at  # type: ignore[union-attr]
        s.add(
            Payment(
                booking_id=booking.id,
                gateway="mock",
                gateway_order_id=f"o_{booking.id}",
                gateway_payment_id=f"p_{booking.id}",
                status=PaymentStatus.captured,
                amount_paise=amount + fee,
                **({"created_at": at} if at else {}),
            )  # fmt: skip
        )
        await s.commit()
    return booking


async def test_the_numbers_add_up_from_the_bookings_and_refunds(client, freeze_time):
    freeze_time(NOW)
    host = await make_user(username="busy_host")
    party = await make_party(
        host, start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 20, 3)]
    )
    a = await paid_booking(party)
    await paid_booking(party)
    await paid_booking(party, amount=100000, fee=5000)
    async with SessionLocal() as s:  # one guest got part of the ticket back
        pay = (await s.scalars(select(Payment).where(Payment.booking_id == a.id))).one()
        s.add(
            Refund(
                booking_id=a.id,
                payment_id=pay.id,
                reason=RefundReason.guest_cancel,
                ticket_paise=25000,
                fee_paise=0,
                amount_paise=25000,
                status=RefundStatus.processed,
            )
        )
        await s.commit()
    m = (await client.get(BASE + "?days=30", headers=await admin_headers())).json()
    assert m["gmv_paise"] == 52500 * 2 + 105000 == 210000
    assert m["refunded_paise"] == 25000 and m["net_paise"] == 185000
    assert m["refund_rate_percent"] == 11.9
    assert m["bookings"] == 3 and m["seats"] == 3
    # fees 2500+2500+5000 plus 5% commission on 50000+50000+100000 = 10000
    assert m["platform_revenue_paise"] == 10000 + 10000
    assert m["top_hosts"][0]["name"] == "busy_host" and m["top_hosts"][0]["sales_paise"] == 200000
    assert m["top_parties"][0]["name"] == party.title
    assert m["live_parties"] >= 1


async def test_the_daily_series_covers_every_day_and_old_activity_stays_out(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(
        await make_user(), start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 20, 0)]
    )
    await paid_booking(party, at=NOW - timedelta(days=2))
    await paid_booking(party, at=NOW - timedelta(days=40))  # outside a 30 day window
    m = (await client.get(BASE + "?days=7", headers=await admin_headers())).json()
    assert len(m["daily"]) == 7 and m["daily"][-1]["day"] == NOW.date().isoformat()
    two_days_ago = (NOW - timedelta(days=2)).date().isoformat()
    day = next(d for d in m["daily"] if d["day"] == two_days_ago)
    assert day["gmv_paise"] == 52500 and day["bookings"] == 1
    assert m["bookings"] == 1 and m["gmv_paise"] == 52500
    wide = (await client.get(BASE + "?days=90", headers=await admin_headers())).json()
    assert wide["bookings"] == 2


async def test_the_queues_count_what_waits_for_the_team(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    await make_party(host, status=PartyStatus.in_review)
    guest = await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    async with SessionLocal() as s:
        s.add(
            Report(
                reporter_id=guest.id, party_id=party.id, category=ReportCategory.safety, urgent=True
            )
        )
        s.add(Report(reporter_id=guest.id, party_id=party.id, category=ReportCategory.other))
        await s.commit()
    done = await ended_party(await make_user())
    await paid(done, BookingStatus.completed)
    async with SessionLocal() as s:  # nobody scanned in: held for the team
        await s.execute(update(Booking).values(checked_in_at=None))
        await s.commit()
    freeze_time(DUE)
    await run_payouts(DUE)
    q = (await client.get(BASE, headers=await admin_headers())).json()["queues"]
    assert q["listings_in_review"] == 1 and q["open_reports"] == 2 and q["urgent_reports"] == 1
    assert q["held_payouts"] == 1


async def test_only_admins_can_see_the_business_numbers(client):
    user = await make_user()
    assert (await client.get(BASE)).status_code == 401
    assert (await client.get(BASE, headers=auth(user))).status_code == 403
    assert (await client.get(BASE + "?days=0", headers=await admin_headers())).status_code == 422
    empty = (await client.get(BASE, headers=await admin_headers())).json()
    assert (
        empty["gmv_paise"] == 0 and empty["refund_rate_percent"] == 0.0 and empty["top_hosts"] == []
    )
