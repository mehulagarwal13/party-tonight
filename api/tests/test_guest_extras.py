import io
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from PIL import Image
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, PaymentStatus
from app.models.memory import PartyMemory
from app.models.notification import Notification
from app.models.payment import Payment
from app.models.refund import Refund
from app.services.tickets import make_ticket_token, parse_ticket, parse_ticket_token
from app.workers.follow_alerts import alert_followers

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def confirmed(*, days=5, **kw):
    host = await make_user(is_host=True)
    guest = await make_user(username="giver")
    party = await make_party(host, start_at=NOW + timedelta(days=days))
    booking = await make_booking(party, guest, quantity=3, **kw)
    return host, guest, party, booking


# ---- names for the other seats ----


async def test_a_guest_names_their_other_seats_and_the_host_sees_them(client):
    host, guest, party, booking = await confirmed()
    r = await client.put(
        f"/api/v1/me/bookings/{booking.id}/companions",
        json={"names": ["  Ravi   Menon ", "Meera", ""]},
        headers=auth(guest),
    )
    assert r.status_code == 200, r.text
    assert r.json()["companions"] == ["Ravi Menon", "Meera"]
    g = await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(host))
    assert g.json()["guests"][0]["companions"] == ["Ravi Menon", "Meera"]


async def test_names_are_limited_to_the_seats_and_belong_to_the_booker(client):
    _host, guest, _party, booking = await confirmed()
    three = ["A", "B", "C"]  # 3 seats means 2 other people
    r = await client.put(
        f"/api/v1/me/bookings/{booking.id}/companions", json={"names": three}, headers=auth(guest)
    )
    assert r.status_code == 422
    stranger = await make_user()
    r = await client.put(
        f"/api/v1/me/bookings/{booking.id}/companions",
        json={"names": ["A"]},
        headers=auth(stranger),
    )
    assert r.status_code == 404


# ---- passing a ticket on ----


async def test_a_ticket_moves_once_and_the_old_qr_code_stops_working(client):
    host, giver, party, booking = await confirmed()
    friend = await make_user(username="friend")
    old = make_ticket_token(booking.id)
    r = await client.post(
        f"/api/v1/me/bookings/{booking.id}/transfer",
        json={"username": "Friend"},
        headers=auth(giver),
    )
    assert r.status_code == 204, r.text
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        assert (row.guest_id, row.ticket_version) == (friend.id, 1)
        assert row.transferred_at is not None
    assert (
        await client.get(f"/api/v1/me/bookings/{booking.id}", headers=auth(giver))
    ).status_code == 404
    mine = await client.get(f"/api/v1/me/bookings/{booking.id}", headers=auth(friend))
    token = mine.json()["ticket_token"]
    assert token != old and parse_ticket(token) == (booking.id, 1)
    assert parse_ticket_token(token) == booking.id
    assert mine.json()["transferred"] is True and mine.json()["can_transfer"] is False
    note = None
    async with SessionLocal() as s:
        note = await s.scalar(select(Notification).where(Notification.user_id == friend.id))
    assert note and note.kind == NotificationKind.ticket_transferred
    again = await client.post(
        f"/api/v1/me/bookings/{booking.id}/transfer",
        json={"username": "giver"},
        headers=auth(friend),
    )
    assert again.status_code == 409 and again.json()["code"] == "already_transferred"


async def test_door_staff_refuse_the_old_qr_and_accept_the_new_one(client):
    host, giver, party, booking = await confirmed(days=0)  # a party starting now
    newowner = await make_user(username="newowner")
    async with SessionLocal() as s:
        p = await s.get(type(party), party.id)
        p.start_at, p.end_at = NOW - timedelta(minutes=10), NOW + timedelta(hours=3)
        row = await s.get(Booking, booking.id)
        row.guest_id = newowner.id
        row.ticket_version = 1
        await s.commit()
    scan = "/api/v1/host/checkin"
    old = await client.post(scan, headers=auth(host), json={"token": make_ticket_token(booking.id)})
    assert old.status_code == 409 and old.json()["code"] == "ticket_replaced"
    new = await client.post(
        scan, headers=auth(host), json={"token": make_ticket_token(booking.id, 1)}
    )
    assert new.status_code == 200, new.text
    forged = await client.post(
        scan, headers=auth(host), json={"token": f"{booking.id}.1.{'0' * 32}"}
    )
    assert forged.status_code == 400


@pytest.mark.parametrize(
    "case",
    [
        "unknown",
        "self",
        "host",
        "too_late",
        "unconfirmed",
        "already_booked",
        "blocked",
        "blocked_giver",
        "underage",
    ],
)
async def test_a_ticket_only_goes_to_someone_who_could_have_booked_it(client, case):
    host, giver, party, booking = await confirmed(days=0 if case == "too_late" else 5)
    friend = await make_user(username="friend")
    target = {"unknown": "nobody", "self": "giver", "host": None}.get(case, "friend")
    if target is None:
        async with SessionLocal() as s:
            from app.models.profile import Profile

            target = (await s.get(Profile, host.id)).username
    if case == "too_late":
        async with SessionLocal() as s:
            p = await s.get(type(party), party.id)
            p.start_at = NOW + timedelta(hours=1)
            await s.commit()
    if case == "unconfirmed":
        async with SessionLocal() as s:
            (await s.get(Booking, booking.id)).status = BookingStatus.pending_payment
            await s.commit()
    if case == "already_booked":
        await make_booking(party, friend)
    if case == "blocked":
        r = await client.put(
            "/api/v1/me/blocks/hostman", headers=auth(friend)
        )  # not a user: 404 ok
        from app.models.block import Block

        async with SessionLocal() as s:
            s.add(Block(blocker_id=host.id, blocked_id=friend.id))
            await s.commit()
    if case == "blocked_giver":  # the friend blocked the giver: no way round it with a ticket
        from app.models.block import Block

        async with SessionLocal() as s:
            s.add(Block(blocker_id=friend.id, blocked_id=giver.id))
            await s.commit()
    if case == "underage":
        async with SessionLocal() as s:
            from app.models.party import Party

            (await s.get(Party, party.id)).min_age = 60
            await s.commit()
    r = await client.post(
        f"/api/v1/me/bookings/{booking.id}/transfer", json={"username": target}, headers=auth(giver)
    )
    assert r.status_code in (404, 409, 403, 422), (case, r.status_code, r.text)
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).guest_id == giver.id  # it never moved


async def test_whoever_is_given_a_ticket_cannot_cancel_it_for_money(client):
    host, giver, party, booking = await confirmed()
    friend = await make_user(username="friend")
    async with SessionLocal() as s:
        s.add(
            Payment(
                booking_id=booking.id, gateway="mock", gateway_order_id="o", gateway_payment_id="p",
                status=PaymentStatus.captured, amount_paise=150000,
            )
        )  # fmt: skip
        await s.commit()
    await client.post(
        f"/api/v1/me/bookings/{booking.id}/transfer",
        json={"username": "friend"},
        headers=auth(giver),
    )
    preview = await client.get(f"/api/v1/me/bookings/{booking.id}", headers=auth(friend))
    assert preview.json()["refund_preview"]["total_paise"] == 0
    r = await client.post(f"/api/v1/me/bookings/{booking.id}/cancel", headers=auth(friend))
    assert r.status_code == 200
    async with SessionLocal() as s:
        paid_back = await s.scalar(select(func.coalesce(func.sum(Refund.amount_paise), 0)))
    assert paid_back == 0  # nothing went to the original payer on the new owner's say-so


# ---- following hosts ----


async def test_following_a_host_and_hearing_about_their_new_party(client):
    host = await make_user(username="hosty", is_host=True)
    fan = await make_user()
    other = await make_user()
    r = await client.put("/api/v1/me/following/hosty", headers=auth(fan))
    assert r.status_code == 204
    assert (
        await client.put("/api/v1/me/following/hosty", headers=auth(fan))
    ).status_code == 204  # twice
    assert [
        h["username"] for h in (await client.get("/api/v1/me/following", headers=auth(fan))).json()
    ] == ["hosty"]
    assert (await client.get("/api/v1/u/hosty")).json()["followers"] == 1
    party = await make_party(host, start_at=NOW + timedelta(days=1))
    async with SessionLocal() as s:
        from app.models.party import Party

        (await s.get(Party, party.id)).published_at = NOW
        await s.commit()
    async with SessionLocal() as s:
        assert await alert_followers(s, NOW) == 1
        assert await alert_followers(s, NOW) == 0  # only once
        await s.commit()
    async with SessionLocal() as s:
        kinds = (
            await s.scalars(select(Notification.kind).where(Notification.user_id == fan.id))
        ).all()
        assert kinds == [NotificationKind.followed_host_party]
        assert await s.scalar(select(func.count()).where(Notification.user_id == other.id)) == 0
    await client.delete("/api/v1/me/following/hosty", headers=auth(fan))
    assert (await client.get("/api/v1/u/hosty")).json()["followers"] == 0


async def test_you_cannot_follow_yourself_a_missing_person_or_someone_who_blocked_you(client):
    host = await make_user(username="hosty", is_host=True)
    await make_user(username="plain")
    assert (await client.put("/api/v1/me/following/hosty", headers=auth(host))).status_code == 422
    assert (await client.put("/api/v1/me/following/nobody", headers=auth(host))).status_code == 404
    # anyone can be followed now (a friend, not only a host)
    assert (await client.put("/api/v1/me/following/plain", headers=auth(host))).status_code == 204
    fan = await make_user()
    await client.put(
        "/api/v1/me/blocks/"
        + (await client.get("/api/v1/me", headers=auth(fan))).json()["username"],
        headers=auth(host),
    )
    assert (await client.put("/api/v1/me/following/hosty", headers=auth(fan))).status_code == 403


async def test_a_blocked_follower_is_not_alerted(client):
    host = await make_user(username="hosty", is_host=True)
    fan = await make_user(username="fan")
    friend = await make_user(username="friend")
    for u in (fan, friend):
        await client.put("/api/v1/me/following/hosty", headers=auth(u))
    await client.put("/api/v1/me/blocks/fan", headers=auth(host))
    party = await make_party(host, start_at=NOW + timedelta(days=1))
    async with SessionLocal() as s:
        from app.models.party import Party

        (await s.get(Party, party.id)).published_at = NOW
        await s.commit()
    async with SessionLocal() as s:
        assert await alert_followers(s, NOW) == 1  # the friend, not the blocked fan
        await s.commit()
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).where(Notification.user_id == fan.id)) == 0


# ---- photos from the night ----


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "tan").save(buf, "PNG")
    return buf.getvalue()


async def over(host, **kw):
    start = NOW - timedelta(days=1)
    return await make_party(
        host, status=PartyStatus.completed, start_at=start, end_at=start + timedelta(hours=4), **kw
    )


async def post_photo(client, user, party, caption="Great night"):
    return await client.post(
        f"/api/v1/parties/{party.id}/memories",
        files={"file": ("a.png", png(), "image/png")},
        data={"caption": caption},
        headers=auth(user),
    )


async def test_people_who_came_add_photos_and_everyone_can_see_them(client):
    host = await make_user(is_host=True)
    party = await over(host)
    guest = await make_user()
    await make_booking(
        party, guest, status=BookingStatus.completed, checked_in_at=NOW - timedelta(days=1)
    )
    r = await post_photo(client, guest, party)
    assert r.status_code == 201, r.text
    assert r.json()["caption"] == "Great night" and r.json()["mine"] is True
    seen = await client.get(f"/api/v1/parties/{party.id}/memories")  # signed out
    assert seen.status_code == 200 and len(seen.json()) == 1 and seen.json()[0]["mine"] is False
    assert (await post_photo(client, host, party)).status_code == 201  # the host too


async def test_only_people_who_came_may_post_and_only_for_two_weeks_and_up_to_a_limit(client):
    host = await make_user(is_host=True)
    party = await over(host)
    no_show = await make_user()
    await make_booking(party, no_show, status=BookingStatus.completed)  # never checked in
    assert (await post_photo(client, no_show, party)).status_code == 403
    assert (await post_photo(client, await make_user(), party)).status_code == 403
    for _ in range(5):
        assert (await post_photo(client, host, party)).status_code == 201
    assert (await post_photo(client, host, party)).status_code == 409
    old = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=30),
        end_at=NOW - timedelta(days=29),
    )
    assert (await post_photo(client, host, old)).status_code == 409
    live = await make_party(host)
    assert (await post_photo(client, host, live)).status_code == 404  # not finished


async def test_the_host_or_the_author_can_remove_a_photo_but_nobody_else(client):
    host = await make_user(is_host=True)
    party = await over(host)
    guest = await make_user()
    await make_booking(party, guest, status=BookingStatus.completed, checked_in_at=NOW)
    mid = (await post_photo(client, guest, party)).json()["id"]
    other = await make_user()
    assert (await client.delete(f"/api/v1/memories/{mid}", headers=auth(other))).status_code == 404
    assert (await client.delete(f"/api/v1/memories/{mid}", headers=auth(host))).status_code == 204
    again = (await post_photo(client, guest, party)).json()["id"]
    assert (
        await client.delete(f"/api/v1/memories/{again}", headers=auth(guest))
    ).status_code == 204
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(PartyMemory)) == 0


# ---- the receipt and where a refund is ----


async def test_the_receipt_shows_the_charge_the_discount_and_each_refund(client):
    host, guest, party, booking = await confirmed()
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        row.amount_paise, row.discount_paise, row.fee_paise = 135000, 15000, 6750
        s.add(
            Payment(
                booking_id=booking.id, gateway="mock", gateway_order_id="o9", gateway_payment_id="pay_9",
                status=PaymentStatus.partially_refunded, amount_paise=141750,
            )
        )  # fmt: skip
        await s.commit()
        pay = await s.scalar(select(Payment.id))
        from app.models.enums import RefundReason, RefundStatus

        s.add(
            Refund(
                booking_id=booking.id, payment_id=pay, reason=RefundReason.guest_cancel,
                ticket_paise=50000, fee_paise=0, amount_paise=50000, status=RefundStatus.pending,
            )
        )  # fmt: skip
        await s.commit()
    r = await client.get(f"/api/v1/me/bookings/{booking.id}/receipt", headers=auth(guest))
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["number"].startswith("PP-") and (b["list_paise"], b["discount_paise"]) == (
        150000,
        15000,
    )
    assert (b["ticket_paise"], b["fee_paise"], b["total_paise"], b["paid_paise"]) == (
        135000,
        6750,
        141750,
        141750,
    )
    assert b["payment_ref"] == "pay_9" and b["refunded_paise"] == 50000
    assert b["refunds"][0]["status"] == "pending" and "bank" in b["refunds"][0]["note"]
    assert b["seller_gstin"] is None  # nothing is invented before registration
    other = await make_user()
    assert (
        await client.get(f"/api/v1/me/bookings/{booking.id}/receipt", headers=auth(other))
    ).status_code == 404
