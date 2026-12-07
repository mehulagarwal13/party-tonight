import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.adapters.payments import GatewayRefund
from app.core.db import SessionLocal
from app.models.booking import Booking, Waitlist
from app.models.enums import (
    BookingMode,
    BookingStatus,
    NotificationKind,
    PartyStatus,
    PaymentStatus,
    WaitlistStatus,
)
from app.models.notification import Notification
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.refund import Refund
from app.services import bookings, refunds
from app.services.bookings import expire_due_holds
from app.services.tickets import parse_ticket_token

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
START = NOW + timedelta(days=5)
H = timedelta(hours=1)


async def setup(
    freeze_time,
    *,
    quantity=10,
    price=50000,
    mode=BookingMode.instant,
    policy=None,
    address="12 Secret Lane",
):
    freeze_time(NOW)
    host = await make_user(username="hosty")
    party = await make_party(
        host,
        start_at=START,
        tiers=[("Regular", price, quantity, 0)],
        capacity=quantity,
        address=address,
    )
    async with SessionLocal() as s:
        p = await s.get(Party, party.id)
        p.booking_mode = mode  # type: ignore[union-attr]
        if policy:
            p.cancellation_policy = policy  # type: ignore[union-attr]
        await s.commit()
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()
    return host, party, tier.id


async def counters(tier_id):
    async with SessionLocal() as s:
        t = (await s.scalars(select(TicketTier).where(TicketTier.id == tier_id))).one()
        return t.sold, t.held


async def book(client, guest, tier_id, quantity=1, note=None):
    body = {"tier_id": str(tier_id), "quantity": quantity}
    if note:
        body["note"] = note
    return await client.post("/api/v1/bookings", headers=auth(guest), json=body)


async def row(booking_id) -> Booking:
    async with SessionLocal() as s:
        return (
            await s.scalars(select(Booking).where(Booking.id == uuid.UUID(str(booking_id))))
        ).one()


# ---------- creating a booking ----------


async def test_an_instant_booking_holds_the_seats_for_ten_minutes_and_prices_on_the_server(
    client, freeze_time
):
    _, party, tier = await setup(freeze_time)
    guest = await make_user()
    r = await book(client, guest, tier, 2)
    assert r.status_code == 201
    b = r.json()
    assert (b["status"], b["quantity"], b["ticket_paise"], b["fee_paise"], b["total_paise"]) == (
        "pending_payment",
        2,
        100000,
        5000,
        105000,
    )
    assert (
        b["seconds_left"] == 600 and b["ticket_token"] is None and b["address"] is None
    )  # nothing private yet
    assert await counters(tier) == (0, 2)
    stored = await row(b["id"])
    assert stored.commission_bps == 500 and stored.hold_expires_at == NOW + 10 * timedelta(
        minutes=1
    )


async def test_the_client_cannot_set_the_price(client, freeze_time):
    _, _, tier = await setup(freeze_time)
    guest = await make_user()
    r = await client.post(
        "/api/v1/bookings",
        headers=auth(guest),
        json={"tier_id": str(tier), "quantity": 1, "amount_paise": 1, "total_paise": 1},
    )
    assert r.status_code == 201 and r.json()["total_paise"] == 52500


async def test_a_free_ticket_confirms_at_once_and_goes_straight_to_sold(client, freeze_time):
    _, _, tier = await setup(freeze_time, price=0)
    guest = await make_user()
    b = (await book(client, guest, tier, 2)).json()
    assert (b["status"], b["total_paise"], b["seconds_left"]) == ("confirmed", 0, None)
    assert b["ticket_token"] and b["address"]["full_address"] == "12 Secret Lane"
    assert await counters(tier) == (2, 0)
    async with SessionLocal() as s:
        assert (
            await s.scalars(select(Notification.kind).where(Notification.user_id == guest.id))
        ).one() == NotificationKind.booking_confirmed


async def test_request_mode_records_the_request_without_holding_a_seat(client, freeze_time):
    host, _, tier = await setup(freeze_time, mode=BookingMode.request)
    guest = await make_user()
    b = (await book(client, guest, tier, 1, note="Friend of Meera")).json()
    assert (b["status"], b["request_note"], b["seconds_left"]) == (
        "requested",
        "Friend of Meera",
        None,
    )
    assert await counters(tier) == (0, 0)
    async with SessionLocal() as s:
        n = (await s.scalars(select(Notification).where(Notification.user_id == host.id))).one()
        assert n.kind == NotificationKind.booking_request and "asked to join" in n.body


async def test_a_request_for_more_seats_than_exist_is_refused(client, freeze_time):
    _, _, tier = await setup(freeze_time, quantity=1, mode=BookingMode.request)
    r = await book(client, await make_user(), tier, 2)
    assert r.status_code == 409 and r.json()["code"] == "sold_out"


async def test_booking_rules(client, freeze_time):
    host, party, tier = await setup(freeze_time)
    guest = await make_user()
    assert (await book(client, host, tier)).json()["code"] == "own_party"
    kid = await make_user(dob=date(2010, 1, 1))
    assert (await book(client, kid, tier)).json()["code"] == "underage"
    assert (await book(client, guest, uuid.uuid4())).status_code == 404
    for q in (0, 5):
        assert (await book(client, guest, tier, q)).status_code == 422
    assert (await client.post("/api/v1/bookings", json={"tier_id": str(tier)})).status_code == 401
    async with SessionLocal() as s:  # a tier whose sale window has closed
        (await s.get(TicketTier, tier)).sale_ends_at = NOW - H  # type: ignore[union-attr]
        await s.commit()
    assert (await book(client, guest, tier)).json()["code"] == "sale_ended"
    assert await counters(tier) == (0, 0)  # nothing leaked


@pytest.mark.parametrize(
    "status",
    [PartyStatus.draft, PartyStatus.in_review, PartyStatus.cancelled, PartyStatus.completed],
)
async def test_only_live_parties_can_be_booked(client, freeze_time, status):
    _, party, tier = await setup(freeze_time)
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).status = status  # type: ignore[union-attr]
        await s.commit()
    assert (await book(client, await make_user(), tier)).status_code == 404


async def test_a_party_that_has_ended_cannot_be_booked(client, freeze_time):
    _, party, tier = await setup(freeze_time)
    freeze_time(party.end_at + timedelta(seconds=1))
    assert (await book(client, await make_user(), tier)).status_code == 404


async def test_one_active_booking_per_guest_and_party_and_no_double_hold(client, freeze_time):
    _, _, tier = await setup(freeze_time)
    guest = await make_user()
    first = (await book(client, guest, tier, 2)).json()
    again = await book(client, guest, tier, 1)
    assert again.status_code == 409 and again.json()["code"] == "already_booked"
    assert await counters(tier) == (0, 2)  # the second attempt held nothing
    await client.post(f"/api/v1/me/bookings/{first['id']}/cancel", headers=auth(guest))
    assert (
        await book(client, guest, tier, 1)
    ).status_code == 201  # after cancelling they may book again


# ---------- the launch-gate test: never oversell ----------


async def test_fifty_simultaneous_bookings_never_oversell(client, freeze_time):
    _, party, tier = await setup(freeze_time, quantity=10)
    guests = [await make_user() for _ in range(50)]
    results = await asyncio.gather(*[book(client, g, tier, 1) for g in guests])
    codes = [r.status_code for r in results]
    assert codes.count(201) == 10 and codes.count(409) == 40  # exactly the seats that exist
    assert {r.json()["code"] for r in results if r.status_code == 409} == {"sold_out"}
    sold, held = await counters(tier)
    assert (sold, held) == (0, 10) and sold + held <= 10
    async with SessionLocal() as s:
        active = (
            await s.execute(
                select(func.count()).select_from(Booking).where(Booking.party_id == party.id)
            )
        ).scalar_one()
    assert active == 10  # no booking row exists for the 40 who were turned away


async def test_mixed_group_sizes_never_exceed_the_seats(client, freeze_time):
    _, party, tier = await setup(freeze_time, quantity=25)
    guests = [await make_user() for _ in range(30)]
    sizes = [1 + (i % 4) for i in range(30)]
    results = await asyncio.gather(
        *[book(client, g, tier, n) for g, n in zip(guests, sizes, strict=True)]
    )
    taken = sum(r.json()["quantity"] for r in results if r.status_code == 201)
    sold, held = await counters(tier)
    assert held == taken <= 25 and sold == 0
    assert all(r.json()["code"] == "sold_out" for r in results if r.status_code == 409)


async def test_the_database_itself_refuses_overselling(client, freeze_time):
    _, _, tier = await setup(freeze_time, quantity=3)
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError

    async with SessionLocal() as s:
        with pytest.raises(IntegrityError):
            await s.execute(update(TicketTier).where(TicketTier.id == tier).values(sold=2, held=2))


# ---------- holds expire ----------


async def run_expiry(now):
    async with SessionLocal() as s:
        n = await expire_due_holds(s, now)
        await s.commit()
    return n


async def test_a_hold_expires_after_ten_minutes_and_the_seats_come_back(client, freeze_time):
    _, _, tier = await setup(freeze_time)
    guest = await make_user()
    b = (await book(client, guest, tier, 3)).json()
    assert await run_expiry(NOW + timedelta(minutes=10) - timedelta(seconds=1)) == 0  # not yet
    assert await counters(tier) == (0, 3)
    assert await run_expiry(NOW + timedelta(minutes=10)) == 1  # exactly at the deadline
    assert (await row(b["id"])).status == BookingStatus.expired and await counters(tier) == (0, 0)
    assert await run_expiry(NOW + timedelta(hours=1)) == 0  # running again releases nothing twice
    assert await counters(tier) == (0, 0)


async def test_expiry_leaves_paid_requested_and_other_bookings_alone(client, freeze_time):
    host, party, tier = await setup(freeze_time)
    paid = await make_booking(party, await make_user(), status=BookingStatus.confirmed)
    asked = await make_booking(party, await make_user(), status=BookingStatus.requested)
    stale = await make_booking(
        party, await make_user(), status=BookingStatus.pending_payment, hold_expires_at=NOW - H
    )
    assert await run_expiry(NOW) == 1
    assert (await row(paid.id)).status == BookingStatus.confirmed
    assert (await row(asked.id)).status == BookingStatus.requested
    assert (await row(stale.id)).status == BookingStatus.expired


# ---------- paying (through the real webhook path) ----------


async def test_pay_then_the_signed_webhook_confirms_and_reveals_the_ticket(client, freeze_time):
    _, _, tier = await setup(freeze_time)
    guest = await make_user()
    b = (await book(client, guest, tier, 1)).json()
    pay = await client.post(f"/api/v1/bookings/{b['id']}/pay", headers=auth(guest))
    assert pay.status_code == 200 and pay.json()["amount_paise"] == 52500
    assert (
        await client.post(f"/api/v1/bookings/{b['id']}/pay", headers=auth(guest))
    ).json() == pay.json()  # the same order
    before = (await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(guest))).json()
    assert (
        before["status"] == "pending_payment"
        and before["ticket_token"] is None
        and before["address"] is None
    )
    paid = await client.post(
        f"/api/v1/dev/mock-pay/{pay.json()['order_id']}"
    )  # stands in for the provider's webhook
    assert paid.status_code == 200
    after = (await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(guest))).json()
    assert after["status"] == "confirmed" and after["seconds_left"] is None
    assert parse_ticket_token(after["ticket_token"]) == uuid.UUID(b["id"])  # a genuine QR token
    assert after["address"] == {"full_address": "12 Secret Lane", "address_notes": "Ring bell 2"}
    assert await counters(tier) == (1, 0)


async def test_nobody_else_can_pay_for_or_see_my_booking(client, freeze_time):
    _, _, tier = await setup(freeze_time)
    guest, other = await make_user(), await make_user()
    b = (await book(client, guest, tier, 1)).json()
    assert (
        await client.post(f"/api/v1/bookings/{b['id']}/pay", headers=auth(other))
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(other))
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/me/bookings/{b['id']}/cancel", headers=auth(other))
    ).status_code == 404
    assert (await client.get(f"/api/v1/me/bookings/{b['id']}")).status_code == 401
    assert (await row(b["id"])).status == BookingStatus.pending_payment


async def test_a_payment_that_arrives_after_the_hold_expired_is_refunded_in_full(
    client, freeze_time, monkeypatch
):
    class Gateway:
        calls: list[int] = []

        async def refund(self, *, payment_id, amount_paise, idempotency_key):
            self.calls.append(amount_paise)
            return GatewayRefund(refund_id="gw", status="processed")

    gw = Gateway()
    monkeypatch.setattr(refunds, "get_gateway", lambda: gw)
    _, _, tier = await setup(freeze_time)
    guest = await make_user()
    b = (await book(client, guest, tier, 1)).json()
    order = (await client.post(f"/api/v1/bookings/{b['id']}/pay", headers=auth(guest))).json()
    await run_expiry(NOW + timedelta(minutes=11))  # the hold lapses before the money arrives
    await client.post(f"/api/v1/dev/mock-pay/{order['order_id']}")
    assert (await row(b["id"])).status == BookingStatus.expired and await counters(tier) == (0, 0)
    assert gw.calls == [52500]  # everything went back, ticket and fee
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.refunded


async def test_confirming_twice_is_safe_and_a_dead_booking_cannot_be_confirmed(client, freeze_time):
    _, party, tier = await setup(freeze_time)
    ok = await make_booking(
        party, await make_user(), status=BookingStatus.pending_payment, hold_expires_at=NOW + H
    )
    async with SessionLocal() as s:
        from sqlalchemy import update

        await s.execute(update(TicketTier).where(TicketTier.id == tier).values(held=1))
        await s.commit()
    for _ in range(2):
        async with SessionLocal() as s:
            await bookings.confirm_booking(s, ok.id)
            await s.commit()
    assert await counters(tier) == (1, 0)  # moved once, not twice
    gone = await make_booking(party, await make_user(), status=BookingStatus.expired)
    cancelled = await make_booking(
        party, await make_user(), status=BookingStatus.cancelled_by_guest
    )
    from app.core.errors import ApiError

    for booking, code in ((gone, "booking_expired"), (cancelled, "not_confirmable")):
        async with SessionLocal() as s:
            with pytest.raises(ApiError) as e:
                await bookings.confirm_booking(s, booking.id)
        assert e.value.status_code == 409 and e.value.code == code


# ---------- request to join: the host decides ----------


async def test_the_host_approves_a_request_and_the_guest_has_two_hours_to_pay(client, freeze_time):
    host, party, tier = await setup(freeze_time, mode=BookingMode.request)
    guest = await make_user()
    b = (await book(client, guest, tier, 2)).json()
    async with SessionLocal() as s:
        out = await bookings.approve_request(s, uuid.UUID(b["id"]), host.id)
        await s.commit()
    assert out.status == BookingStatus.pending_payment
    stored = await row(b["id"])
    assert stored.hold_expires_at == NOW + 2 * H and stored.decided_at == NOW
    assert await counters(tier) == (0, 2)
    detail = (await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(guest))).json()
    assert detail["seconds_left"] == 7200 and detail["ticket_token"] is None
    async with SessionLocal() as s:
        kinds = (
            await s.scalars(select(Notification.kind).where(Notification.user_id == guest.id))
        ).all()
        assert NotificationKind.request_approved in kinds


async def test_approval_rules(client, freeze_time):
    host, party, tier = await setup(freeze_time, quantity=1, mode=BookingMode.request)
    first, second = await make_user(), await make_user()
    a = (await book(client, first, tier, 1)).json()
    b = (await book(client, second, tier, 1)).json()
    from app.core.errors import ApiError

    async def attempt(who, booking_id, fn=bookings.approve_request):
        async with SessionLocal() as s:
            try:
                await fn(s, uuid.UUID(booking_id), who)
                await s.commit()
                return "ok"
            except ApiError as e:
                await s.rollback()
                return e.code

    assert await attempt(uuid.uuid4(), a["id"]) == "not_found"  # not this party's host
    assert await attempt(host.id, a["id"]) == "ok"
    assert await attempt(host.id, a["id"]) == "not_a_request"  # twice is refused
    assert (
        await attempt(host.id, b["id"]) == "sold_out"
    )  # the last seat is already held for someone
    assert (
        await row(b["id"])
    ).status == BookingStatus.requested  # and the failed approval changed nothing
    assert await counters(tier) == (0, 1)
    assert await attempt(host.id, b["id"], bookings.reject_request) == "ok"
    assert (await row(b["id"])).status == BookingStatus.rejected


async def test_approving_a_free_request_confirms_it_directly(client, freeze_time):
    host, _, tier = await setup(freeze_time, price=0, mode=BookingMode.request)
    guest = await make_user()
    b = (await book(client, guest, tier, 2)).json()
    async with SessionLocal() as s:
        out = await bookings.approve_request(s, uuid.UUID(b["id"]), host.id)
        await s.commit()
    assert out.status == BookingStatus.confirmed and await counters(tier) == (2, 0)


# ---------- cancelling ----------


class FakeGateway:
    def __init__(self):
        self.calls = []

    async def refund(self, *, payment_id, amount_paise, idempotency_key):
        self.calls.append((amount_paise, idempotency_key))
        return GatewayRefund(refund_id=f"gw_{len(self.calls)}", status="processed")


async def paid(client, guest, tier, quantity=1):
    b = (await book(client, guest, tier, quantity)).json()
    order = (await client.post(f"/api/v1/bookings/{b['id']}/pay", headers=auth(guest))).json()
    await client.post(f"/api/v1/dev/mock-pay/{order['order_id']}")
    return b["id"]


async def test_a_guest_cancels_a_paid_booking_and_gets_the_policy_refund(
    client, freeze_time, monkeypatch
):
    from app.models.enums import CancellationPolicy

    gw = FakeGateway()
    monkeypatch.setattr(refunds, "get_gateway", lambda: gw)
    _, _, tier = await setup(
        freeze_time, policy=CancellationPolicy.moderate
    )  # the party is 5 days away: 100% of the ticket
    guest = await make_user()
    bid = await paid(client, guest, tier, 2)
    preview = (
        await client.get(f"/api/v1/me/bookings/{bid}/cancel-preview", headers=auth(guest))
    ).json()
    assert preview == {
        "ticket_refund_paise": 100000,
        "fee_refund_paise": 0,
        "total_paise": 100000,
        "percent": 100,
    }
    shown = (await client.get(f"/api/v1/me/bookings/{bid}", headers=auth(guest))).json()
    assert shown["can_cancel"] is True and shown["refund_preview"]["total_paise"] == 100000
    r = await client.post(f"/api/v1/me/bookings/{bid}/cancel", headers=auth(guest))
    assert (
        r.status_code == 200
        and r.json()["status"] == "cancelled_by_guest"
        and r.json()["ticket_token"] is None
    )
    assert await counters(tier) == (0, 0)  # the seats are back on sale
    assert gw.calls == [(100000, f"{bid}:guest_cancel")]  # the platform fee stays with us
    async with SessionLocal() as s:
        assert (await s.scalars(select(Refund.amount_paise))).one() == 100000
    again = await client.post(f"/api/v1/me/bookings/{bid}/cancel", headers=auth(guest))
    assert again.status_code == 409 and again.json()["code"] == "not_cancellable"
    assert len(gw.calls) == 1  # no second refund


async def test_cancelling_an_unpaid_or_requested_booking_just_frees_what_it_held(
    client, freeze_time
):
    _, _, tier = await setup(freeze_time)
    guest = await make_user()
    b = (await book(client, guest, tier, 3)).json()
    assert await counters(tier) == (0, 3)
    r = await client.post(f"/api/v1/me/bookings/{b['id']}/cancel", headers=auth(guest))
    assert r.json()["status"] == "cancelled_by_guest" and await counters(tier) == (0, 0)
    async with SessionLocal() as s:
        assert (await s.execute(select(func.count()).select_from(Refund))).scalar_one() == 0


async def test_a_guest_cannot_cancel_once_the_party_has_started(client, freeze_time):
    _, party, tier = await setup(freeze_time)
    guest = await make_user()
    bid = await paid(client, guest, tier)
    freeze_time(START)
    r = await client.post(f"/api/v1/me/bookings/{bid}/cancel", headers=auth(guest))
    assert r.status_code == 409 and r.json()["code"] == "already_started"
    assert (await client.get(f"/api/v1/me/bookings/{bid}", headers=auth(guest))).json()[
        "can_cancel"
    ] is False


async def test_host_cancellation_refunds_everything_through_the_same_function(
    client, freeze_time, monkeypatch
):
    gw = FakeGateway()
    monkeypatch.setattr(refunds, "get_gateway", lambda: gw)
    host, _, tier = await setup(freeze_time)
    guest = await make_user()
    bid = await paid(client, guest, tier)
    async with SessionLocal() as s:
        out = await bookings.cancel_booking(s, uuid.UUID(bid), "host")
        await s.commit()
    assert out.status == BookingStatus.cancelled_by_host and gw.calls == [
        (52500, f"{bid}:host_cancel")
    ]
    assert await counters(tier) == (0, 0)


# ---------- the waitlist ----------


async def sold_out_party(client, freeze_time, quantity=2):
    host, party, tier = await setup(freeze_time, quantity=quantity)
    holders = []
    for _ in range(quantity):
        g = await make_user()
        holders.append((g, await paid(client, g, tier, 1)))  # paid, so these seats are really sold
    return host, party, tier, holders


async def join(client, guest, party, tier, quantity=1):
    return await client.post(
        f"/api/v1/parties/{party.id}/waitlist",
        headers=auth(guest),
        json={"tier_id": str(tier), "quantity": quantity},
    )


async def test_waitlist_only_when_the_ticket_is_sold_out(client, freeze_time):
    _, party, tier = await setup(freeze_time, quantity=2)
    guest = await make_user()
    r = await join(client, guest, party, tier)
    assert r.status_code == 409 and r.json()["code"] == "seats_available"


async def test_joining_the_waitlist_and_its_rules(client, freeze_time):
    _, party, tier, holders = await sold_out_party(client, freeze_time)
    a, b = await make_user(), await make_user()
    assert (await join(client, a, party, tier)).json() == {"position": 1}
    freeze_time(NOW + timedelta(seconds=1))  # real joins never share a timestamp; frozen ones would
    assert (await join(client, b, party, tier)).json() == {"position": 2}
    again = await join(client, a, party, tier)
    assert again.status_code == 409 and again.json()["code"] == "already_waiting"
    booked = await join(client, holders[0][0], party, tier)
    assert booked.status_code == 409 and booked.json()["code"] == "already_booked"
    assert (await client.get(f"/api/v1/parties/{party.id}/waitlist", headers=auth(b))).json() == {
        "position": 2
    }
    assert (
        await client.delete(f"/api/v1/parties/{party.id}/waitlist", headers=auth(a))
    ).status_code == 204
    assert (await client.get(f"/api/v1/parties/{party.id}/waitlist", headers=auth(b))).json() == {
        "position": 1
    }  # b moved up
    assert (
        await client.get(f"/api/v1/parties/{party.id}/waitlist", headers=auth(a))
    ).status_code == 404


async def test_a_freed_seat_goes_to_the_first_in_line_and_passes_on_when_unpaid(
    client, freeze_time
):
    _, party, tier, holders = await sold_out_party(client, freeze_time)
    first, second = await make_user(), await make_user()
    await join(client, first, party, tier)
    freeze_time(NOW + timedelta(minutes=1))
    await join(client, second, party, tier)
    leaver, leaver_booking = holders[0]
    await client.post(
        f"/api/v1/me/bookings/{leaver_booking}/cancel", headers=auth(leaver)
    )  # one seat frees up
    async with SessionLocal() as s:
        entries = {e.guest_id: e for e in (await s.scalars(select(Waitlist))).all()}
        assert (
            entries[first.id].status == WaitlistStatus.offered
            and entries[second.id].status == WaitlistStatus.waiting
        )
        offer = (await s.scalars(select(Booking).where(Booking.guest_id == first.id))).one()
        assert (
            offer.status == BookingStatus.pending_payment
            and offer.hold_expires_at == NOW + timedelta(minutes=31)
        )
        assert (
            await s.scalars(select(Notification.kind).where(Notification.user_id == first.id))
        ).one() == NotificationKind.waitlist_offer
    assert await counters(tier) == (
        1,
        1,
    )  # the seat is held for the first person, not free for anyone
    assert await run_expiry(NOW + timedelta(minutes=31)) == 1  # they did not pay in 30 minutes
    async with SessionLocal() as s:
        entries = {e.guest_id: e for e in (await s.scalars(select(Waitlist))).all()}
        assert (
            entries[first.id].status == WaitlistStatus.expired
            and entries[second.id].status == WaitlistStatus.offered
        )
    assert await counters(tier) == (1, 1)


async def test_paying_for_an_offered_seat_completes_the_waitlist_entry(client, freeze_time):
    _, party, tier, holders = await sold_out_party(client, freeze_time)
    waiting = await make_user()
    await join(client, waiting, party, tier)
    await client.post(f"/api/v1/me/bookings/{holders[0][1]}/cancel", headers=auth(holders[0][0]))
    offer = (await client.get("/api/v1/me/bookings", headers=auth(waiting))).json()[0]
    order = (await client.post(f"/api/v1/bookings/{offer['id']}/pay", headers=auth(waiting))).json()
    await client.post(f"/api/v1/dev/mock-pay/{order['order_id']}")
    async with SessionLocal() as s:
        assert (await s.scalars(select(Waitlist.status))).one() == WaitlistStatus.converted
    assert (await client.get(f"/api/v1/me/bookings/{offer['id']}", headers=auth(waiting))).json()[
        "status"
    ] == "confirmed"


async def test_a_group_that_does_not_fit_keeps_its_place_and_the_next_one_gets_the_seat(
    client, freeze_time
):
    _, party, tier, holders = await sold_out_party(client, freeze_time, quantity=3)
    group, single = await make_user(), await make_user()
    await join(client, group, party, tier, 2)
    freeze_time(NOW + timedelta(minutes=1))
    await join(client, single, party, tier, 1)

    async def statuses():
        async with SessionLocal() as s:
            return {e.guest_id: e.status for e in (await s.scalars(select(Waitlist))).all()}

    async def leave(i):
        await client.post(
            f"/api/v1/me/bookings/{holders[i][1]}/cancel", headers=auth(holders[i][0])
        )

    await leave(
        0
    )  # one seat frees: the group of two does not fit, so the single person is offered it
    assert await statuses() == {group.id: WaitlistStatus.waiting, single.id: WaitlistStatus.offered}
    await leave(
        1
    )  # one more frees, but one is held for the single person: still only one free seat
    assert (await statuses())[group.id] == WaitlistStatus.waiting
    await leave(2)  # now two are free: the group gets them
    assert await statuses() == {group.id: WaitlistStatus.offered, single.id: WaitlistStatus.offered}
    assert await counters(tier) == (0, 3)


# ---------- my tickets ----------


async def test_my_bookings_are_split_into_upcoming_and_past(client, freeze_time):
    host, party, tier = await setup(freeze_time)
    guest = await make_user()
    mine = await make_booking(party, guest, status=BookingStatus.confirmed)
    old_party = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=9),
        end_at=NOW - timedelta(days=9) + 4 * H,
    )
    old = await make_booking(old_party, guest, status=BookingStatus.completed)
    later = await make_party(host, start_at=NOW + timedelta(days=9))
    cancelled = await make_booking(later, guest, status=BookingStatus.cancelled_by_guest)
    up = (await client.get("/api/v1/me/bookings", headers=auth(guest))).json()
    past = (
        await client.get("/api/v1/me/bookings", headers=auth(guest), params={"scope": "past"})
    ).json()
    assert [b["id"] for b in up] == [str(mine.id)]
    assert {b["id"] for b in past} == {str(old.id), str(cancelled.id)}
    assert (await client.get("/api/v1/me/bookings", headers=auth(await make_user()))).json() == []
    bad = await client.get("/api/v1/me/bookings", headers=auth(guest), params={"scope": "someday"})
    assert bad.status_code == 422


@pytest.mark.parametrize(
    "status",
    [
        BookingStatus.requested,
        BookingStatus.pending_payment,
        BookingStatus.expired,
        BookingStatus.rejected,
        BookingStatus.cancelled_by_guest,
    ],
)
async def test_no_ticket_and_no_address_until_the_booking_is_confirmed(client, freeze_time, status):
    _, party, _ = await setup(freeze_time)
    guest = await make_user()
    b = await make_booking(party, guest, status=status)
    r = await client.get(f"/api/v1/me/bookings/{b.id}", headers=auth(guest))
    body = r.json()
    assert body["ticket_token"] is None and body["address"] is None
    for secret in ("Secret Lane", "Ring bell"):
        assert secret not in r.text
    for confirmed in (BookingStatus.confirmed, BookingStatus.checked_in):
        g2 = await make_user()
        other = await make_party(await make_user(), address="Elsewhere 5")
        ok = await make_booking(other, g2, status=confirmed)
        shown = (await client.get(f"/api/v1/me/bookings/{ok.id}", headers=auth(g2))).json()
        assert shown["ticket_token"] and shown["address"]["full_address"] == "Elsewhere 5"


# ---------- who is going ----------


async def test_attendees_show_only_safe_fields_and_only_people_who_will_come(client, freeze_time):
    _, party, _ = await setup(freeze_time)
    solo, pair = await make_user(username="solo_guy"), await make_user(username="pair_gal")
    await make_booking(party, solo, status=BookingStatus.confirmed, quantity=1)
    await make_booking(party, pair, status=BookingStatus.checked_in, quantity=2)
    for status in (
        BookingStatus.pending_payment,
        BookingStatus.requested,
        BookingStatus.cancelled_by_guest,
        BookingStatus.expired,
    ):
        await make_booking(party, await make_user(), status=status)
    viewer = await make_user()
    await make_booking(party, viewer, status=BookingStatus.confirmed)  # only guests may look
    stranger = await make_user()
    r = await client.get(f"/api/v1/parties/{party.id}/attendees", headers=auth(stranger))
    assert r.status_code == 403 and r.json()["code"] == "not_allowed"
    r = await client.get(f"/api/v1/parties/{party.id}/attendees", headers=auth(viewer))
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 4 and len(body["people"]) == 3  # 1 + 2 + the viewer, in 3 bookings
    assert {tuple(sorted(p)) for p in body["people"]} == {
        ("age_range", "first_name", "interests", "photo_url", "solo", "verified")
    }
    assert sorted(p["solo"] for p in body["people"]) == [False, True, True]
    for secret in ("solo_guy", "pair_gal", "@example.com", "dob", "phone"):
        assert secret not in r.text
    assert (await client.get(f"/api/v1/parties/{party.id}/attendees")).status_code == 401
    assert (
        await client.get(f"/api/v1/parties/{uuid.uuid4()}/attendees", headers=auth(viewer))
    ).status_code == 404


async def test_someone_blocked_either_way_is_counted_but_not_shown(client, freeze_time):
    """Regression: the list showed a harasser's target, confirming where they would be."""
    from app.models.block import Block

    _, party, _ = await setup(freeze_time)
    me, pest, other = await make_user(), await make_user(), await make_user()
    for u in (me, pest, other):
        await make_booking(party, u, status=BookingStatus.confirmed)
    async with SessionLocal() as s:
        s.add(Block(blocker_id=me.id, blocked_id=pest.id))
        await s.commit()
    for viewer, count in ((pest, 2), (me, 2), (other, 3)):
        body = (
            await client.get(f"/api/v1/parties/{party.id}/attendees", headers=auth(viewer))
        ).json()
        assert body["count"] == 3 and len(body["people"]) == count


async def test_attendees_show_who_is_verified_as_a_yes_or_no_only(client, freeze_time):
    _, party, _ = await setup(freeze_time)
    real, new = await make_user(verified=True), await make_user()
    await make_booking(party, real, status=BookingStatus.confirmed)
    await make_booking(party, new, status=BookingStatus.confirmed)
    r = await client.get(f"/api/v1/parties/{party.id}/attendees", headers=auth(real))
    assert sorted(p["verified"] for p in r.json()["people"]) == [False, True]


async def test_attendee_list_is_capped_at_twelve(client, freeze_time):
    _, party, _ = await setup(freeze_time, quantity=30)
    for _ in range(15):
        await make_booking(party, await make_user(), status=BookingStatus.confirmed)
    viewer = await make_user()
    await make_booking(party, viewer, status=BookingStatus.confirmed)
    body = (await client.get(f"/api/v1/parties/{party.id}/attendees", headers=auth(viewer))).json()
    assert body["count"] == 16 and len(body["people"]) == 12
