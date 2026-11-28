"""The host, guest and platform sides working together through their REAL code (no stand-ins)."""

import uuid
from datetime import UTC, datetime, timedelta

from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import (
    BookingMode,
    BookingStatus,
    NotificationKind,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
)
from app.models.notification import Notification
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.refund import Refund
from app.services.payouts import release_due_payouts
from app.workers.party_lifecycle import complete_finished_parties

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
START = NOW + timedelta(hours=3)
END = START + timedelta(hours=4)


async def live_party(freeze_time, *, mode=BookingMode.instant, price=69900, quantity=5, host=None):
    freeze_time(NOW)
    host = host or await make_user(username="hosty")
    party = await make_party(
        host, start_at=START, end_at=END, capacity=quantity, tiers=[("Regular", price, quantity, 0)]
    )
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).booking_mode = mode  # type: ignore[union-attr]
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()
        await s.commit()
    return host, party, tier.id


async def book(client, guest, tier, qty=1):
    r = await client.post(
        "/api/v1/bookings", headers=auth(guest), json={"tier_id": str(tier), "quantity": qty}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def pay(client, guest, booking_id):
    order = (await client.post(f"/api/v1/bookings/{booking_id}/pay", headers=auth(guest))).json()
    r = await client.post(
        f"/api/v1/dev/mock-pay/{order['order_id']}"
    )  # the signed webhook, through the real handler
    assert r.status_code == 200, r.text


async def counters(tier):
    async with SessionLocal() as s:
        t = (await s.scalars(select(TicketTier).where(TicketTier.id == tier))).one()
        return t.sold, t.held


async def test_the_whole_life_of_a_party_from_booking_to_payout(client, freeze_time):
    host, party, tier = await live_party(freeze_time)
    guest = await make_user(username="guesty")
    b = await book(client, guest, tier)
    assert (
        b["status"] == "pending_payment" and b["total_paise"] == 69900 + 3495
    )  # ticket + 5% platform fee
    await pay(client, guest, b["id"])
    ticket = (await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(guest))).json()
    assert (
        ticket["status"] == "confirmed"
        and ticket["address"]["full_address"] == "12 Secret Lane, Hauz Khas"
    )

    freeze_time(START - timedelta(hours=1))  # doors are open
    scan = await client.post(
        "/api/v1/host/checkin", headers=auth(host), json={"token": ticket["ticket_token"]}
    )
    assert scan.status_code == 200 and scan.json()["guest_first_name"] == "User"
    again = await client.post(
        "/api/v1/host/checkin", headers=auth(host), json={"token": ticket["ticket_token"]}
    )
    assert again.status_code == 409 and again.json()["code"] == "already_checked_in"

    freeze_time(END + timedelta(hours=1))  # the party is over
    async with SessionLocal() as s:
        assert await complete_finished_parties(s, END + timedelta(hours=1)) == 1
        await s.commit()
    async with SessionLocal() as s:
        assert (await s.get(Party, party.id)).status == PartyStatus.completed  # type: ignore[union-attr]
        assert (await s.scalars(select(Booking.status))).one() == BookingStatus.completed
    # both sides rate each other: only possible because the guest really checked in
    rated = await client.post(
        "/api/v1/reviews",
        headers=auth(guest),
        json={"party_id": str(party.id), "subject": "hosty", "stars": 5},
    )
    assert rated.status_code == 201 and rated.json()["subject_rating_avg"] == 5.0
    back = await client.post(
        "/api/v1/reviews",
        headers=auth(host),
        json={"party_id": str(party.id), "subject": "guesty", "stars": 4},
    )
    assert back.status_code == 201

    freeze_time(
        END + timedelta(hours=73)
    )  # three days after the end (a new host): the money is released
    async with SessionLocal() as s:
        assert await release_due_payouts(s, END + timedelta(hours=73)) == {
            "released": 1,
            "paused": 0,
            "held": 0,
        }
        await s.commit()
    async with SessionLocal() as s:
        payout = (await s.scalars(select(Payout))).one()
    assert (
        payout.status == PayoutStatus.released and payout.amount_paise == 69900 - 3495
    )  # ticket minus 5% commission
    shown = (await client.get("/api/v1/host/dashboard", headers=auth(host))).json()
    assert (
        shown["totals"]["expected_payout_paise"] == payout.amount_paise
    )  # the host sees exactly what they are paid
    assert shown["totals"]["seats_sold"] == 1


async def test_host_cancel_runs_through_the_real_guest_cancel_and_refund_code(client, freeze_time):
    host, party, tier = await live_party(freeze_time)
    paid_a, paid_b, unpaid = await make_user(), await make_user(), await make_user()
    for g in (paid_a, paid_b):
        await pay(client, g, (await book(client, g, tier))["id"])
    await book(client, unpaid, tier)  # holds a seat but never pays
    assert await counters(tier) == (2, 1)

    r = await client.post(
        f"/api/v1/host/parties/{party.id}/cancel",
        headers=auth(host),
        json={"reason": "I am unwell"},
    )
    assert r.status_code == 200
    body = r.json()
    assert (
        body["guests_cancelled"],
        body["strike_added"],
        body["strikes"],
        body["party"]["status"],
    ) == (3, True, 1, "cancelled")
    assert await counters(tier) == (0, 0)  # every seat is back on sale
    async with SessionLocal() as s:
        assert set((await s.scalars(select(Booking.status))).all()) == {
            BookingStatus.cancelled_by_host
        }
        refunds = (await s.scalars(select(Refund))).all()
        assert sorted(x.amount_paise for x in refunds) == [
            73395,
            73395,
        ]  # ticket AND platform fee, to each paying guest
        assert set(
            (
                await s.scalars(
                    select(Payment.status).where(Payment.status != PaymentStatus.created)
                )
            ).all()
        ) == {PaymentStatus.refunded}
        told = (
            await s.scalars(
                select(Notification).where(Notification.kind == NotificationKind.booking_cancelled)
            )
        ).all()
        assert len(told) == 3 and all(
            "I am unwell" in n.body or n.data.get("reason") == "I am unwell" for n in told
        )  # type: ignore[union-attr]
        assert (
            await s.scalars(select(Profile.strikes).where(Profile.user_id == host.id))
        ).one() == 1
    assert (await client.get("/api/v1/parties")).json()["items"] == []  # gone from the feed
    again = await client.post(
        f"/api/v1/host/parties/{party.id}/cancel", headers=auth(host), json={"reason": "Twice over"}
    )
    assert again.status_code == 409


async def test_host_approval_runs_through_the_real_request_code(client, freeze_time):
    host, party, tier = await live_party(freeze_time, mode=BookingMode.request)
    asked, declined = await make_user(), await make_user()
    one = await book(client, asked, tier)
    two = await book(client, declined, tier)
    assert one["status"] == two["status"] == "requested" and await counters(tier) == (0, 0)

    ok = await client.post(f"/api/v1/host/bookings/{one['id']}/approve", headers=auth(host))
    assert ok.status_code == 200 and ok.json()["status"] == "pending_payment"
    assert await counters(tier) == (0, 1)  # the seat is now held for them
    mine = (await client.get(f"/api/v1/me/bookings/{one['id']}", headers=auth(asked))).json()
    assert mine["seconds_left"] == 7200  # two hours to pay
    await pay(client, asked, one["id"])
    assert (await client.get(f"/api/v1/me/bookings/{one['id']}", headers=auth(asked))).json()[
        "status"
    ] == "confirmed"
    listed = (
        await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(host))
    ).json()
    assert listed["counts"]["confirmed"] == 1 and listed["counts"]["requested"] == 1

    no = await client.post(f"/api/v1/host/bookings/{two['id']}/reject", headers=auth(host))
    assert no.status_code == 200 and no.json()["status"] == "rejected"
    async with SessionLocal() as s:
        kinds = (await s.scalars(select(Notification.kind))).all()
    assert {
        NotificationKind.booking_request,
        NotificationKind.request_approved,
        NotificationKind.request_rejected,
        NotificationKind.booking_confirmed,
    } <= set(kinds)
    twice = await client.post(f"/api/v1/host/bookings/{one['id']}/approve", headers=auth(host))
    assert twice.status_code == 409 and twice.json()["code"] == "not_a_request"
    stranger = await make_user()
    assert (
        await client.post(f"/api/v1/host/bookings/{two['id']}/approve", headers=auth(stranger))
    ).status_code == 404


async def test_a_report_during_the_party_holds_the_hosts_money_until_the_team_resolves_it(
    client, freeze_time
):
    host, party, tier = await live_party(freeze_time)
    admin = await make_user(role="admin")  # type: ignore[arg-type]
    guest = await make_user(username="guesty")
    b = await book(client, guest, tier)
    await pay(client, guest, b["id"])
    freeze_time(START - timedelta(hours=1))
    token = (await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(guest))).json()[
        "ticket_token"
    ]
    await client.post("/api/v1/host/checkin", headers=auth(host), json={"token": token})
    freeze_time(START + timedelta(hours=1))  # during the party
    rep = await client.post(
        "/api/v1/reports",
        headers=auth(guest),
        json={"party_id": str(party.id), "category": "safety", "details": "Felt unsafe"},
    )
    assert rep.status_code == 201 and rep.json()["urgent"] is True

    late = END + timedelta(hours=73)
    freeze_time(late)
    async with SessionLocal() as s:
        await complete_finished_parties(s, late)
        assert await release_due_payouts(s, late) == {
            "released": 0,
            "paused": 1,
            "held": 0,
        }  # held: a report is open
        await s.commit()
    listed = (await client.get("/api/v1/admin/reports", headers=auth(admin))).json()
    assert listed[0]["urgent"] is True
    await client.post(
        f"/api/v1/admin/reports/{listed[0]['id']}/resolve",
        headers=auth(admin),
        json={"outcome": "resolved", "notes": "Spoke to both"},
    )
    run = await client.post("/api/v1/admin/payouts/run", headers=auth(admin))
    assert run.json() == {"released": 1, "paused": 0, "held": 0}  # resolving it let the money go
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payout.status))).one() == PayoutStatus.released
        count = (await s.execute(select(func.count()).select_from(Payout))).scalar_one()
    assert count == 1 and uuid.UUID(str(party.id))
