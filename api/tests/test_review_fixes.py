"""One test per problem found in the independent review, so none can come back."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import PASSWORD, auth, make_user
from sqlalchemy import select
from test_promos import balance, book, code_row, give_credit, make_code, setup, tier_of

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.dispute import Dispute
from app.models.enums import (
    BookingStatus,
    DisputeStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    Role,
)
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.services import bookings, profiles, promotions
from app.services.bookings import expire_due_holds
from app.services.payouts import party_money

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def feed(client, **params):
    r = await client.get("/api/v1/parties", params=params)
    assert r.status_code == 200, r.text
    return [i["title"] for i in r.json()["items"]]


# ---- privacy ----


async def test_two_pins_in_the_same_grid_cell_cannot_be_told_apart_by_searching(client):
    host = await make_user()
    await make_party(host, title="A", lat=28.5512, lng=77.2033, start_at=NOW + timedelta(days=1))
    await make_party(
        host, title="B", lat=28.5549, lng=77.2078, start_at=NOW + timedelta(days=1)
    )  # same 1 km cell, other pin
    probes = [(28.535 + i * 0.0007, 77.19 + j * 0.0007) for i in range(40) for j in range(40)]
    sees = {"A": set(), "B": set()}
    for lat, lng in probes[::7]:
        for name in await feed(client, lat=lat, lng=lng, radius_km=1):
            sees[name].add((lat, lng))
    assert sees["A"] == sees["B"] and sees["A"]  # a search never separates them


async def test_the_host_surname_cannot_be_found_through_public_search(client):
    host = await make_user(full_name="Asha Venkataraman")
    await make_party(host, title="Terrace", start_at=NOW + timedelta(days=1))
    assert await feed(client, q="terrace asha") == ["Terrace"]  # a first name is public anyway
    assert await feed(client, q="terrace venk") == []
    assert await feed(client, q="terrace raman") == []


async def test_a_host_cannot_probe_guest_surnames_with_the_guest_search(client):
    host = await make_user(is_host=True)
    party = await make_party(host, start_at=NOW + timedelta(days=2))
    await make_booking(party, await make_user(full_name="Meera Kulkarni"))
    url = f"/api/v1/host/parties/{party.id}/guests"
    same = [
        len((await client.get(url, params={"q": q}, headers=auth(host))).json()["guests"])
        for q in ("Meera", "Meera Ku", "Meera Z", "Meera Kulkarnix")
    ]
    assert same == [1, 1, 1, 1]  # whatever follows the first word changes nothing


async def test_a_far_future_day_is_refused_not_a_crash(client):
    for bad in ("9999-12-31", "1900-01-01"):
        assert (await client.get("/api/v1/parties", params={"on": bad})).status_code == 422


async def over(host):
    start = NOW - timedelta(days=1)
    return await make_party(
        host, status=PartyStatus.completed, start_at=start, end_at=start + timedelta(hours=4)
    )


async def test_photos_hide_who_took_them_from_signed_out_people_and_respect_blocks(client):
    import io

    from PIL import Image

    host = await make_user(is_host=True)
    party = await over(host)
    a, b = await make_user(full_name="Asha Rao"), await make_user(full_name="Ben Roy")
    for u in (a, b):
        await make_booking(party, u, status=BookingStatus.completed, checked_in_at=NOW)
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "tan").save(buf, "PNG")
    for u in (a, b):
        r = await client.post(
            f"/api/v1/parties/{party.id}/memories",
            files={"file": ("a.png", buf.getvalue(), "image/png")},
            headers=auth(u),
        )
        assert r.status_code == 201
    anon = (await client.get(f"/api/v1/parties/{party.id}/memories")).json()
    assert len(anon) == 2 and {m["author_first_name"] for m in anon} == {""}
    assert {m["author_photo_url"] for m in anon} == {None}
    signed = (await client.get(f"/api/v1/parties/{party.id}/memories", headers=auth(a))).json()
    assert {m["author_first_name"] for m in signed} == {"Asha", "Ben"}
    await client.put(f"/api/v1/me/blocks/{await _username(b)}", headers=auth(a))
    mine = (await client.get(f"/api/v1/parties/{party.id}/memories", headers=auth(a))).json()
    assert [m["author_first_name"] for m in mine] == ["Asha"]  # not the one I blocked
    # a guest the host blocked cannot add photos to that host's party
    await client.put(f"/api/v1/me/blocks/{await _username(b)}", headers=auth(host))
    again = await client.post(
        f"/api/v1/parties/{party.id}/memories",
        files={"file": ("a.png", buf.getvalue(), "image/png")},
        headers=auth(b),
    )
    assert again.status_code == 403


async def _username(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).username


async def test_a_hindi_party_title_still_downloads_its_guest_list(client):
    host = await make_user(is_host=True)
    party = await make_party(host, title="दिवाली पार्टी", start_at=NOW + timedelta(days=2))
    await make_booking(party, await make_user())
    r = await client.get(f"/api/v1/host/parties/{party.id}/guests.csv", headers=auth(host))
    assert r.status_code == 200
    r.headers["content-disposition"].encode("latin-1")  # would raise if not plain
    assert "guests-party.csv" in r.headers["content-disposition"]


async def test_inviting_an_unverified_person_gives_the_same_answer_as_no_such_person(
    client, monkeypatch
):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "enforce_trust_gates", True)
    host = await make_user(is_host=True, verified=True, phone_verified=True)
    party = await make_party(host, start_at=NOW + timedelta(days=2))
    await make_user(username="plainperson")  # not verified
    unverified = await client.post(
        f"/api/v1/host/parties/{party.id}/cohosts",
        json={"username": "plainperson"},
        headers=auth(host),
    )
    nobody = await client.post(
        f"/api/v1/host/parties/{party.id}/cohosts",
        json={"username": "nosuchperson"},
        headers=auth(host),
    )
    assert (unverified.status_code, unverified.json()["message"]) == (
        nobody.status_code,
        nobody.json()["message"],
    )


async def test_the_door_teams_access_ends_a_day_after_the_party(client):
    host = await make_user(username="hosty", is_host=True)
    helper = await make_user(username="helper")
    party = await make_party(
        host, start_at=NOW - timedelta(hours=6), end_at=NOW - timedelta(hours=2)
    )
    await client.post(
        f"/api/v1/host/parties/{party.id}/cohosts", json={"username": "helper"}, headers=auth(host)
    )
    await client.post(f"/api/v1/me/cohosting/{party.id}/accept", headers=auth(helper))
    url = f"/api/v1/host/parties/{party.id}/guests"
    assert (await client.get(url, headers=auth(helper))).status_code == 200
    from app.core import clock

    clock_now = NOW + timedelta(days=2)
    import app.core.clock as c

    c.utcnow = lambda: clock_now  # noqa: ARG005 - pinned time again, two days later
    assert (await client.get(url, headers=auth(helper))).status_code == 404
    assert (await client.get(url, headers=auth(host))).status_code == 200
    _ = clock


async def test_an_update_does_not_go_to_a_guest_who_blocked_the_host(client):
    host = await make_user(username="hosty", is_host=True)
    party = await make_party(host, start_at=NOW + timedelta(days=2))
    kept, blocker = await make_user(), await make_user()
    for u in (kept, blocker):
        await make_booking(party, u)
    await client.put("/api/v1/me/blocks/hosty", headers=auth(blocker))
    await client.post(
        f"/api/v1/host/parties/{party.id}/announcements",
        json={"text": "Doors at seven"},
        headers=auth(host),
    )
    from app.models.notification import Notification

    async with SessionLocal() as s:
        got = (
            await s.scalars(select(Notification.user_id).where(Notification.title.like("Update%")))
        ).all()
    assert got == [kept.id]


async def test_deleting_an_account_also_erases_the_free_text_they_wrote(client):
    host = await make_user(is_host=True)
    party = await over(host)
    me = await make_user()
    b = await make_booking(party, me, status=BookingStatus.completed)
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        row.request_note, row.companions = "my private note", ["A Friend"]
        await s.commit()
    await client.post(
        "/api/v1/support",
        json={"category": "other", "subject": "Hello there", "text": "my phone is 99999"},
        headers=auth(me),
    )
    async with SessionLocal() as s:
        await profiles.delete_account(s, me.id, PASSWORD)
        await s.commit()
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        assert row.request_note is None and row.companions == []
    export_text = ""
    from app.models.support import SupportMessage

    async with SessionLocal() as s:
        export_text = " ".join((await s.scalars(select(SupportMessage.text))).all())
    assert "99999" not in export_text


# ---- money ----


async def test_a_ticket_bought_with_a_code_or_credit_cannot_be_given_away(client):
    host, party = await setup()
    await make_code(client, host, "WELCOME", first_booking_only=True)
    giver = await make_user()
    friend = await make_user(username="friend")
    b = (await book(client, giver, party, "WELCOME")).json()
    async with SessionLocal() as s:
        (await s.get(Booking, uuid.UUID(b["id"]))).status = BookingStatus.confirmed
        await s.commit()
    detail = await client.get(f"/api/v1/me/bookings/{b['id']}", headers=auth(giver))
    assert detail.json()["can_transfer"] is False
    r = await client.post(
        f"/api/v1/me/bookings/{b['id']}/transfer", json={"username": "friend"}, headers=auth(giver)
    )
    assert r.status_code == 409 and r.json()["code"] == "not_transferable"
    credit_buyer = await make_user()
    await give_credit(credit_buyer, 10000)
    other = await make_party(host, start_at=NOW + timedelta(days=6))
    c = (await book(client, credit_buyer, other)).json()
    assert c["credit_used_paise"] == 10000
    _ = friend


async def test_an_admin_refund_gives_back_the_credit_and_the_code_use(client):
    host, party = await setup()
    admin = await make_user(role=Role.admin)
    await make_code(client, host, "TENOFF", kind="flat", value=5000, max_uses=1)
    guest = await make_user()
    await give_credit(guest, 20000)
    b = (await book(client, guest, party, "TENOFF")).json()
    assert b["credit_used_paise"] > 0
    async with SessionLocal() as s:
        row = await s.get(Booking, uuid.UUID(b["id"]))
        row.status = BookingStatus.confirmed
        s.add(
            Payment(
                booking_id=row.id, gateway="mock", gateway_order_id="o", gateway_payment_id="p",
                status=PaymentStatus.captured, amount_paise=b["total_paise"],
            )
        )  # fmt: skip
        await s.commit()
    assert await balance(guest) == 20000 - b["credit_used_paise"]
    r = await client.post(
        f"/api/v1/admin/bookings/{b['id']}/refund",
        json={"reason": "Event problem"},
        headers=auth(admin),
    )
    assert r.status_code == 200, r.text
    assert await balance(guest) == 20000  # credit back
    assert (await code_row("TENOFF")).used == 0  # use back
    async with SessionLocal() as s:  # and a second release does nothing more
        row = await s.get(Booking, uuid.UUID(b["id"]))
        await promotions.release(s, row)
        await s.commit()
    assert await balance(guest) == 20000 and (await code_row("TENOFF")).used == 0


async def test_a_host_cancelling_gives_credit_back_even_to_a_guest_who_cancelled_earlier(client):
    host, party = await setup()
    guest = await make_user()
    await give_credit(guest, 10000)
    b = (await book(client, guest, party)).json()
    async with SessionLocal() as s:
        row = await s.get(Booking, uuid.UUID(b["id"]))
        row.status = BookingStatus.confirmed
        s.add(
            Payment(
                booking_id=row.id, gateway="mock", gateway_order_id="o2", gateway_payment_id="p2",
                status=PaymentStatus.captured, amount_paise=b["total_paise"],
            )
        )  # fmt: skip
        await s.commit()
    await client.post(f"/api/v1/me/bookings/{b['id']}/cancel", headers=auth(guest))  # forfeits it
    assert await balance(guest) == 0
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/cancel",
        json={"reason": "Host is unwell"},
        headers=auth(host),
    )
    assert r.status_code == 200, r.text
    assert await balance(guest) == 10000  # the party never happened


async def test_a_request_nobody_answered_expires_when_the_party_ends_and_frees_the_code(client):
    host, party = await setup()
    from app.models.enums import BookingMode
    from app.models.party import Party

    async with SessionLocal() as s:
        (await s.get(Party, party.id)).booking_mode = BookingMode.request
        await s.commit()
    await make_code(client, host, "ASKME", max_uses=1)
    guest = await make_user()
    t = await tier_of(party)
    async with SessionLocal() as s:
        b = await bookings.create_booking(s, guest.id, t.id, 1, None, "ASKME")
        await s.commit()
        bid = b.id
    assert (await code_row("ASKME")).used == 1
    async with SessionLocal() as s:
        assert await expire_due_holds(s, NOW + timedelta(days=1)) == 0  # party not over yet
        await s.commit()
    async with SessionLocal() as s:
        assert await expire_due_holds(s, NOW + timedelta(days=30)) == 1
        await s.commit()
        assert (await s.get(Booking, bid)).status == BookingStatus.expired
    assert (await code_row("ASKME")).used == 0


async def test_a_lost_chargeback_is_not_paid_to_the_host_and_a_paid_one_stays_on_the_statement(
    client,
):
    host = await make_user(is_host=True)
    end = NOW - timedelta(days=10)
    party = await make_party(
        host, status=PartyStatus.completed, start_at=end - timedelta(hours=4), end_at=end,
        tiers=[("Regular", 50000, 20, 0)],
    )  # fmt: skip
    kept = await make_booking(
        party, await make_user(), status=BookingStatus.completed, commission_bps=500
    )
    lost = await make_booking(
        party, await make_user(), status=BookingStatus.completed, commission_bps=500
    )
    async with SessionLocal() as s:
        pay = Payment(
            booking_id=lost.id, gateway="mock", gateway_order_id="ol", gateway_payment_id="pl",
            status=PaymentStatus.captured, amount_paise=52500,
        )  # fmt: skip
        s.add(pay)
        await s.flush()
        s.add(
            Dispute(
                booking_id=lost.id, payment_id=pay.id, amount_paise=52500, status=DisputeStatus.lost
            )
        )
        await s.commit()
        money = (await party_money(s, [party.id]))[party.id]
    assert (
        money.seats == 1 and money.gross_paise == 50000
    )  # only the booking the bank did not take back
    # a payout already sent stays on the host's statement even if a booking is refunded afterwards
    async with SessionLocal() as s:
        s.add(
            Payout(
                party_id=party.id,
                host_id=host.id,
                amount_paise=47500,
                status=PayoutStatus.paid,
                release_after=end,
                paid_at=end,
                payment_reference="UTR9",
            )
        )
        (await s.get(Booking, kept.id)).status = BookingStatus.refunded
        await s.commit()
    e = (await client.get("/api/v1/host/earnings", headers=auth(host))).json()
    assert (
        e["rows"][0]["net_paise"] == 47500
        and e["paid_paise"] == 47500
        and e["rows"][0]["reference"] == "UTR9"
    )
