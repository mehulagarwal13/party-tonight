"""Controls against fake parties: no check-in means no money, trust is earned by real parties,
new hosts are limited, strangers cannot freeze a host's money, and admins can take a listing down."""

import uuid
from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_trusted_host, make_user
from sqlalchemy import select
from test_listing_rules import complete_draft, submit
from test_payouts import DUE, END, START, ended_party, paid

from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PayoutStatus,
    ReportCategory,
    ReportStatus,
    Role,
)
from app.models.party import Party
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.review import Report
from app.services.host_trust import PAYOUT_DELAY_TRUSTED, trusted_hosts
from app.services.payouts import release_due_payouts

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


async def run(now):
    async with SessionLocal() as s:
        out = await release_due_payouts(s, now)
        await s.commit()
    return out


async def payout_rows():
    async with SessionLocal() as s:
        return list((await s.scalars(select(Payout))).all())


async def admin():
    return await make_user(role=Role.admin)


# ---------- no check-in, no money ----------


async def test_a_party_with_no_check_ins_never_pays_out_on_its_own():
    party = await ended_party(await make_user())
    await paid(party, BookingStatus.completed)
    async with SessionLocal() as s:  # nobody was scanned at the door
        from app.models.booking import Booking

        for b in (await s.scalars(select(Booking))).all():
            b.checked_in_at = None
        await s.commit()
    for later in (DUE, DUE + timedelta(days=30)):
        assert await run(later) == {"released": 0, "paused": 0, "held": 1}
    (p,) = await payout_rows()
    assert p.status == PayoutStatus.held and p.released_at is None and p.amount_paise == 47500


async def test_an_admin_can_release_a_held_payout_and_it_is_audited(client):
    boss = await admin()
    party = await ended_party(await make_user())
    await paid(party, BookingStatus.completed)
    async with SessionLocal() as s:
        from app.models.booking import Booking

        for b in (await s.scalars(select(Booking))).all():
            b.checked_in_at = None
        await s.commit()
    await run(DUE)
    (p,) = await payout_rows()
    url = f"/api/v1/admin/payouts/{p.id}/release"
    assert (await client.post(url, json={"reason": "Checked with host"})).status_code == 401
    stranger = await make_user()
    r = await client.post(url, headers=auth(stranger), json={"reason": "Checked with host"})
    assert r.status_code == 403
    r = await client.post(url, headers=auth(boss), json={"reason": "Checked with host"})
    assert r.status_code == 204
    (p,) = await payout_rows()
    assert p.status == PayoutStatus.released and p.released_at is not None
    again = await client.post(url, headers=auth(boss), json={"reason": "Checked with host"})
    assert again.status_code == 409 and again.json()["code"] == "not_held"
    async with SessionLocal() as s:
        assert (await s.scalars(select(AuditLog.action))).all() == ["payout.release"]
    assert await run(DUE + timedelta(days=1)) == {"released": 0, "paused": 0, "held": 0}


async def test_a_payout_paused_by_a_report_cannot_be_released_by_hand(client):
    boss, guest = await admin(), await make_user()
    party = await ended_party(await make_user())
    await paid(party)
    async with SessionLocal() as s:
        s.add(Report(reporter_id=guest.id, party_id=party.id, category=ReportCategory.safety))
        await s.commit()
    await run(DUE)
    (p,) = await payout_rows()
    r = await client.post(
        f"/api/v1/admin/payouts/{p.id}/release",
        headers=auth(boss),
        json={"reason": "Just let it go"},
    )
    assert r.status_code == 409 and (await payout_rows())[0].status == PayoutStatus.paused
    r = await client.post(
        f"/api/v1/admin/payouts/{uuid.uuid4()}/release",
        headers=auth(boss),
        json={"reason": "Just let it go"},
    )
    assert r.status_code == 404


async def test_the_host_checking_themselves_in_is_not_evidence():
    host = await make_user()
    party = await ended_party(host)
    await make_booking(party, host, status=BookingStatus.completed, checked_in_at=START)
    async with SessionLocal() as s:  # make the booking look paid so there is money to hold
        from app.models.booking import Booking
        from app.models.enums import PaymentStatus
        from app.models.payment import Payment

        b = (await s.scalars(select(Booking))).one()
        b.amount_paise = 50000
        s.add(
            Payment(
                booking_id=b.id,
                gateway="mock",
                gateway_order_id="o",
                gateway_payment_id="p",
                status=PaymentStatus.captured,
                amount_paise=50000,
            )  # fmt: skip
        )
        await s.commit()
    assert (await run(DUE))["held"] == 1


async def test_a_refunded_out_party_closes_its_held_payout_to_zero(client):
    boss = await admin()
    party = await ended_party(await make_user())
    await paid(party, BookingStatus.completed)
    async with SessionLocal() as s:
        from app.models.booking import Booking

        for b in (await s.scalars(select(Booking))).all():
            b.checked_in_at = None
        await s.commit()
    await run(DUE)
    r = await client.post(
        f"/api/v1/admin/parties/{party.id}/refund-all",
        headers=auth(boss),
        json={"reason": "The party never happened"},
    )
    assert r.status_code == 200 and r.json()["bookings_refunded"] == 1
    again = await client.post(
        f"/api/v1/admin/parties/{party.id}/refund-all",
        headers=auth(boss),
        json={"reason": "The party never happened"},
    )
    assert again.json()["refunded_paise"] == 0  # a repeat refunds nothing more
    assert await run(DUE + timedelta(hours=1)) == {"released": 0, "paused": 0, "held": 0}
    (p,) = await payout_rows()
    assert p.amount_paise == 0


# ---------- trust is earned ----------


async def completed_party(host, guests):
    party = await make_party(
        host, status=PartyStatus.completed, start_at=START, end_at=END,
    )  # fmt: skip
    for _ in range(guests):
        await make_booking(
            party, await make_user(), status=BookingStatus.completed, checked_in_at=START
        )
    return party


async def trusted(host):
    async with SessionLocal() as s:
        return host.id in await trusted_hosts(s, [host.id])


async def test_trust_needs_two_parties_with_three_different_guests_each():
    host = await make_user()
    await completed_party(host, 3)
    assert not await trusted(host)  # one party is not enough
    await completed_party(host, 2)
    assert not await trusted(host)  # two guests is not enough
    await completed_party(host, 3)
    assert await trusted(host)


async def test_listing_alone_or_a_live_party_never_earns_trust():
    host = await make_user()
    await make_party(host, status=PartyStatus.live)
    await make_party(host, status=PartyStatus.live)
    await make_party(host, status=PartyStatus.completed, start_at=START, end_at=END)  # no guests
    await make_party(host, status=PartyStatus.completed, start_at=START, end_at=END)
    assert not await trusted(host)


async def test_one_guest_booking_many_times_counts_once():
    host, friend = await make_user(), await make_user()
    for _ in range(2):
        party = await make_party(host, status=PartyStatus.completed, start_at=START, end_at=END)
        await make_booking(party, friend, status=BookingStatus.completed, checked_in_at=START)
    assert not await trusted(host)


async def test_a_report_takes_the_credit_back_until_it_is_dismissed():
    host = await make_user()
    parties = [await completed_party(host, 3), await completed_party(host, 3)]
    assert await trusted(host)
    reporter = await make_user()
    async with SessionLocal() as s:
        report = Report(
            reporter_id=reporter.id, party_id=parties[0].id, category=ReportCategory.safety
        )
        s.add(report)
        await s.commit()
        report_id = report.id
    assert not await trusted(host)  # open
    for status, expected in ((ReportStatus.resolved, False), (ReportStatus.dismissed, True)):
        async with SessionLocal() as s:
            (await s.get(Report, report_id)).status = status  # type: ignore[union-attr]
            await s.commit()
        assert await trusted(host) is expected


async def test_new_hosts_wait_three_days_but_trusted_hosts_one():
    new_host = await make_user()
    old_host = await make_trusted_host()
    mine, theirs = await ended_party(new_host), await ended_party(old_host)
    await paid(mine)
    await paid(theirs)
    assert (await run(END + PAYOUT_DELAY_TRUSTED))["released"] == 1  # only the trusted host
    assert {p.host_id for p in await payout_rows()} == {old_host.id}
    assert (await run(DUE))["released"] == 1
    assert {p.host_id for p in await payout_rows()} == {old_host.id, new_host.id}


# ---------- new hosts are limited ----------


async def test_a_new_host_cannot_flood_the_marketplace(client):
    host = await make_user()
    first = await complete_draft(client, host)
    assert (await submit(client, host, first)).json()["party"]["status"] == "in_review"
    second = await complete_draft(client, host)
    r = await submit(client, host, second)
    assert r.status_code == 409 and r.json()["code"] == "new_host_limit"
    async with SessionLocal() as s:  # the first one is finished and cancelled: room again
        (await s.get(Party, uuid.UUID(first))).status = PartyStatus.cancelled  # type: ignore[union-attr]
        await s.commit()
    assert (await submit(client, host, second)).status_code == 200


async def test_the_second_listing_of_a_host_with_one_live_party_is_not_unreviewed(client):
    """Before: one live party made a host 'trusted', so the next ten skipped review."""
    host = await make_user()
    await make_party(host, status=PartyStatus.live)
    pid = await complete_draft(client, host)
    assert (await submit(client, host, pid)).status_code == 409


async def test_a_trusted_host_can_have_many_parties(client):
    host = await make_trusted_host()
    for _ in range(3):
        pid = await complete_draft(client, host)
        assert (await submit(client, host, pid)).json()["party"]["status"] == "live"


# ---------- who can report, and what two reports do ----------


async def report(client, user, party, category=ReportCategory.fake_listing):
    return await client.post(
        "/api/v1/reports",
        headers=auth(user),
        json={"party_id": str(party.id), "category": category.value, "details": "Looks fake"},
    )


async def test_strangers_cannot_report_a_party_but_guests_and_the_host_can(client, freeze_time):
    freeze_time(NOW)
    host, guest, stranger = await make_user(), await make_user(), await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    await make_booking(party, guest)
    pending = await make_user()
    await make_booking(party, pending, status=BookingStatus.pending_payment)
    for who in (stranger, pending):
        r = await report(client, who, party)
        assert r.status_code == 403 and r.json()["code"] == "not_allowed"
    assert (await report(client, guest, party, ReportCategory.safety)).status_code == 201
    assert (await report(client, host, party, ReportCategory.other)).status_code == 201


async def test_two_different_guests_calling_a_coming_party_fake_take_it_off_sale(
    client, freeze_time
):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    a, b = await make_user(), await make_user()
    await make_booking(party, a)
    await make_booking(party, b)

    async def status():
        async with SessionLocal() as s:
            return (await s.get(Party, party.id)).status  # type: ignore[union-attr]

    await report(client, a, party)
    await report(client, a, party)  # the same person twice is still one
    assert await status() == PartyStatus.live
    await report(client, b, party, ReportCategory.safety)  # another category does not count
    assert await status() == PartyStatus.live
    await report(client, b, party)
    assert await status() == PartyStatus.in_review
    feed = (await client.get("/api/v1/parties")).json()["items"]
    assert str(party.id) not in [i["id"] for i in feed]


async def test_reports_never_pull_a_party_that_is_already_running(client, freeze_time):
    freeze_time(NOW)
    party = await make_party(
        await make_user(), start_at=NOW - timedelta(hours=1), end_at=NOW + timedelta(hours=3)
    )
    a, b = await make_user(), await make_user()
    await make_booking(party, a)
    await make_booking(party, b)
    await report(client, a, party)
    await report(client, b, party)
    async with SessionLocal() as s:
        assert (await s.get(Party, party.id)).status == PartyStatus.live  # type: ignore[union-attr]


# ---------- admin take-down ----------


async def test_taking_a_party_down_refunds_everyone_and_gives_a_strike(client, freeze_time):
    freeze_time(NOW)
    boss, host = await admin(), await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 20, 2)]
    )
    for _ in range(2):
        await paid(party, BookingStatus.confirmed)
    url = f"/api/v1/admin/parties/{party.id}/takedown"
    body = {"reason": "Address does not exist"}
    assert (await client.post(url, headers=auth(await make_user()), json=body)).status_code == 403
    r = await client.post(url, headers=auth(boss), json=body)
    assert r.status_code == 200 and r.json() == {"guests_refunded": 2, "strikes": 1}
    async with SessionLocal() as s:
        p = await s.get(Party, party.id)
        assert p.status == PartyStatus.cancelled and p.cancel_reason == body["reason"]  # type: ignore[union-attr]
        assert (await s.get(Profile, host.id)).strikes == 1  # type: ignore[union-attr]
        assert (await s.scalars(select(AuditLog.action))).all() == ["party.takedown"]
    again = await client.post(url, headers=auth(boss), json=body)
    assert again.status_code == 409 and again.json()["code"] == "not_cancellable"


async def test_a_running_party_cannot_be_taken_down(client, freeze_time):
    freeze_time(NOW)
    boss = await admin()
    party = await make_party(
        await make_user(), start_at=NOW - timedelta(hours=1), end_at=NOW + timedelta(hours=3)
    )
    r = await client.post(
        f"/api/v1/admin/parties/{party.id}/takedown",
        headers=auth(boss),
        json={"reason": "Looks very fake"},
    )
    assert r.status_code == 409 and r.json()["code"] == "already_started"


async def test_suspending_a_host_refunds_the_guests_of_their_coming_parties(client, freeze_time):
    freeze_time(NOW)
    boss, host = await admin(), await make_user()
    coming = await make_party(
        host, start_at=NOW + timedelta(days=3), tiers=[("Regular", 50000, 20, 1)]
    )
    running = await make_party(
        host, start_at=NOW - timedelta(hours=1), end_at=NOW + timedelta(hours=3)
    )
    await paid(coming, BookingStatus.confirmed)
    r = await client.post(
        f"/api/v1/admin/users/{host.id}/suspend", headers=auth(boss), json={"reason": "Fraud ring"}
    )
    assert r.status_code == 204
    async with SessionLocal() as s:
        assert (await s.get(Party, coming.id)).status == PartyStatus.cancelled  # type: ignore[union-attr]
        assert (await s.get(Party, running.id)).status == PartyStatus.live  # type: ignore[union-attr]
        from app.models.booking import Booking

        assert (await s.scalars(select(Booking.status))).one() == BookingStatus.cancelled_by_host


# ---------- the payout account ----------


async def test_changing_the_payout_account_pauses_payouts_for_a_week(client, freeze_time):
    from app.models.host_account import HostAccount

    freeze_time(DUE)
    host = await make_user(verified=True, phone_verified=True)
    party = await ended_party(host)
    await paid(party)
    url = "/api/v1/host/onboard"
    one = {"payout_handle": "me@okbank", "agreement": True}
    assert (await client.post(url, headers=auth(host), json=one)).status_code == 201
    again = await client.post(url, headers=auth(host), json=one)  # same handle: not a change
    assert again.status_code == 201
    async with SessionLocal() as s:
        assert (await s.get(HostAccount, host.id)).payout_handle_changed_at is None  # type: ignore[union-attr]
    other = {"payout_handle": "thief@okbank", "agreement": True}
    assert (await client.post(url, headers=auth(host), json=other)).status_code == 201
    assert await run(DUE) == {"released": 0, "paused": 0, "held": 0}  # waiting out the cooldown
    assert await payout_rows() == []
    assert await run(DUE + timedelta(days=7, seconds=1)) == {"released": 1, "paused": 0, "held": 0}


async def test_a_suspended_hosts_payout_account_cannot_be_reused(client):
    boss = await admin()
    banned = await make_user(verified=True, phone_verified=True)
    fresh = await make_user(verified=True, phone_verified=True)
    body = {"payout_handle": "Ring@okbank", "agreement": True}
    await client.post("/api/v1/host/onboard", headers=auth(banned), json=body)
    await client.post(
        f"/api/v1/admin/users/{banned.id}/suspend",
        headers=auth(boss),
        json={"reason": "Fraud ring"},
    )
    r = await client.post(
        "/api/v1/host/onboard", headers=auth(fresh), json=body | {"payout_handle": "ring@okbank"}
    )
    assert r.status_code == 403 and r.json()["code"] == "handle_not_accepted"


# ---------- a new host cannot rewrite an approved listing ----------


async def approved_listing(client, host):
    """A complete listing that an admin has already approved (set live directly)."""
    pid = await complete_draft(client, host)
    async with SessionLocal() as s:
        p = await s.get(Party, uuid.UUID(pid))
        p.status = PartyStatus.live  # type: ignore[union-attr]
        await s.commit()
    return pid


async def test_a_new_hosts_approved_listing_goes_back_to_review_when_it_is_changed(client):
    from test_listing_rules import patch

    host = await make_user()
    pid = await approved_listing(client, host)
    r = await patch(client, host, pid, description="x" * 120)
    assert r.status_code == 200 and r.json()["status"] == "in_review"


async def test_a_trusted_host_or_a_listing_with_guests_is_not_pulled_by_an_edit(client):
    from test_listing_rules import patch

    trusted_one = await make_trusted_host()
    mine = await approved_listing(client, trusted_one)
    r = await patch(client, trusted_one, mine, description="y" * 120)
    assert r.status_code == 200 and r.json()["status"] == "live"
    newbie = await make_user()
    booked = await approved_listing(client, newbie)
    async with SessionLocal() as s:
        party = await s.get(Party, uuid.UUID(booked))
    await make_booking(party, await make_user())  # type: ignore[arg-type]
    r = await patch(client, newbie, booked, description="z" * 120)
    assert r.status_code == 200 and r.json()["status"] == "live"


# ---------- phone codes cannot be used against someone else ----------


async def test_a_stranger_cannot_use_up_the_real_owners_phone_codes(client, monkeypatch):
    from app.services import phone as phone_service

    sent = []

    class Capture:
        async def send(self, phone, code):
            sent.append(phone)

    monkeypatch.setattr(phone_service, "get_otp_sender", lambda: Capture())
    attacker, owner = await make_user(), await make_user()
    body = {"phone": "+919800000001"}
    for _ in range(3):
        assert (
            await client.post("/api/v1/auth/otp/request", headers=auth(attacker), json=body)
        ).status_code == 204
    assert (
        await client.post("/api/v1/auth/otp/request", headers=auth(attacker), json=body)
    ).status_code == 429
    r = await client.post("/api/v1/auth/otp/request", headers=auth(owner), json=body)
    assert r.status_code == 204  # the real owner can still get a code
    assert len(sent) == 4


async def test_one_phone_number_cannot_be_texted_without_limit(client, monkeypatch):
    from app.services import phone as phone_service

    class Capture:
        async def send(self, phone, code):
            return None

    monkeypatch.setattr(phone_service, "get_otp_sender", lambda: Capture())
    body = {"phone": "+919800000002"}
    codes = []
    for _ in range(4):  # four people, three codes each: the 11th request is refused
        who = await make_user()
        for _ in range(3):
            r = await client.post("/api/v1/auth/otp/request", headers=auth(who), json=body)
            codes.append(r.status_code)
    assert codes.count(204) == 10 and codes[-2:] == [429, 429]


# ---------- what the reviewer sees ----------


async def test_the_review_queue_says_who_is_new_and_the_reviewer_can_see_the_whole_listing(client):
    boss, host = await admin(), await make_user()
    pid = await complete_draft(client, host)
    await submit(client, host, pid)
    (row,) = (await client.get("/api/v1/admin/parties", headers=auth(boss))).json()
    assert row["host_new"] is True and row["host_strikes"] == 0 and row["was_live_before"] is False
    full = await client.get(f"/api/v1/admin/parties/{pid}", headers=auth(boss))
    assert full.status_code == 200 and full.json()["full_address"] and full.json()["photos"]
    assert (await client.get(f"/api/v1/admin/parties/{pid}", headers=auth(host))).status_code == 403
    assert (
        await client.get(f"/api/v1/admin/parties/{uuid.uuid4()}", headers=auth(boss))
    ).status_code == 404
