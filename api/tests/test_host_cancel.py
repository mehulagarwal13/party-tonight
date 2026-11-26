import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.main import app
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus
from app.models.profile import Profile
from app.services import bookings, notifications
from app.workers.party_lifecycle import complete_finished_parties

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
START = NOW + timedelta(days=2)


@pytest.fixture
def spies(monkeypatch):
    """Stand-ins for dev-b's cancel_booking and dev-a's send_notification."""
    state = {"cancelled": [], "notified": [], "fail_on": None}

    async def cancel_booking(session, booking_id, by):
        if state["fail_on"] is not None and len(state["cancelled"]) == state["fail_on"]:
            raise RuntimeError("refund failed")
        b = await session.get(Booking, booking_id)
        b.status = BookingStatus.cancelled_by_host
        await session.flush()
        state["cancelled"].append((booking_id, by))
        return b

    async def send_notification(session, user_id, kind, data):
        state["notified"].append((user_id, kind, data))

    monkeypatch.setattr(bookings, "cancel_booking", cancel_booking)
    monkeypatch.setattr(notifications, "send_notification", send_notification)
    return state


async def host_with_guests(freeze_time, statuses, *, status=PartyStatus.live):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(host, status=status, start_at=START)
    made = [await make_booking(party, await make_user(), status=s) for s in statuses]
    return host, party, made


async def strikes(user) -> int:
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).strikes  # type: ignore[union-attr]


def url(party):
    return f"/api/v1/host/parties/{party.id}/cancel"


ACTIVE = [
    BookingStatus.confirmed,
    BookingStatus.confirmed,
    BookingStatus.pending_payment,
    BookingStatus.requested,
]
DONE = [BookingStatus.expired, BookingStatus.cancelled_by_guest, BookingStatus.rejected]


async def test_cancelling_refunds_and_notifies_every_active_guest_and_adds_one_strike(
    client, freeze_time, spies
):
    host, party, made = await host_with_guests(freeze_time, ACTIVE + DONE)
    r = await client.post(url(party), headers=auth(host), json={"reason": "I am unwell"})
    assert r.status_code == 200
    body = r.json()
    assert body["guests_cancelled"] == 4 and body["strike_added"] is True and body["strikes"] == 1
    assert body["party"]["status"] == "cancelled"
    active_ids = {b.id for b in made[:4]}
    assert {bid for bid, by in spies["cancelled"]} == active_ids and {
        by for _, by in spies["cancelled"]
    } == {"host"}
    assert {g for g, _, _ in spies["notified"]} == {b.guest_id for b in made[:4]}
    assert {k for _, k, _ in spies["notified"]} == {NotificationKind.booking_cancelled}
    assert all(d["reason"] == "I am unwell" and d["by"] == "host" for _, _, d in spies["notified"])
    assert await strikes(host) == 1
    async with SessionLocal() as s:
        row = (await s.scalars(select(Booking).where(Booking.id == made[5].id))).one()
        assert row.status == BookingStatus.cancelled_by_guest  # finished bookings are left alone


async def test_cancelling_twice_is_refused_and_adds_no_second_strike(client, freeze_time, spies):
    host, party, _ = await host_with_guests(freeze_time, ACTIVE)
    assert (
        await client.post(url(party), headers=auth(host), json={"reason": "Sorry all"})
    ).status_code == 200
    again = await client.post(url(party), headers=auth(host), json={"reason": "Sorry all"})
    assert again.status_code == 409 and again.json()["code"] == "not_cancellable"
    assert await strikes(host) == 1 and len(spies["cancelled"]) == 4


async def test_no_strike_when_nobody_was_affected(client, freeze_time, spies):
    host, party, _ = await host_with_guests(freeze_time, DONE)
    r = await client.post(url(party), headers=auth(host), json={"reason": "Changed my mind"})
    assert r.json()["strike_added"] is False and r.json()["guests_cancelled"] == 0
    assert await strikes(host) == 0 and spies["cancelled"] == []


async def test_a_party_in_review_can_be_cancelled_without_a_strike(client, freeze_time, spies):
    host, party, _ = await host_with_guests(freeze_time, [], status=PartyStatus.in_review)
    r = await client.post(url(party), headers=auth(host), json={"reason": "Wrong date"})
    assert (
        r.status_code == 200
        and r.json()["party"]["status"] == "cancelled"
        and await strikes(host) == 0
    )


@pytest.mark.parametrize(
    "status",
    [PartyStatus.draft, PartyStatus.rejected, PartyStatus.cancelled, PartyStatus.completed],
)
async def test_only_live_or_in_review_parties_can_be_cancelled(client, freeze_time, spies, status):
    host, party, _ = await host_with_guests(freeze_time, [], status=status)
    r = await client.post(url(party), headers=auth(host), json={"reason": "Not possible"})
    assert r.status_code == 409 and r.json()["code"] == "not_cancellable"


async def test_a_party_that_has_started_cannot_be_cancelled(client, freeze_time, spies):
    host, party, _ = await host_with_guests(freeze_time, ACTIVE)
    freeze_time(START)  # exactly at the start
    r = await client.post(url(party), headers=auth(host), json={"reason": "Too late now"})
    assert r.status_code == 409 and r.json()["code"] == "already_started"
    assert spies["cancelled"] == [] and await strikes(host) == 0


async def test_only_the_host_can_cancel_and_a_reason_is_required(client, freeze_time, spies):
    host, party, _ = await host_with_guests(freeze_time, ACTIVE)
    assert (
        await client.post(url(party), headers=auth(await make_user()), json={"reason": "Not mine"})
    ).status_code == 404
    assert (await client.post(url(party), json={"reason": "Not signed in"})).status_code == 401
    for bad in ({}, {"reason": "no"}, {"reason": "x" * 301}):
        assert (await client.post(url(party), headers=auth(host), json=bad)).status_code == 422
    assert (
        await client.post(
            f"/api/v1/host/parties/{uuid.uuid4()}/cancel",
            headers=auth(host),
            json={"reason": "Nothing here"},
        )
    ).status_code == 404
    assert spies["cancelled"] == [] and await strikes(host) == 0


async def test_if_any_refund_fails_nothing_is_cancelled(freeze_time, spies):
    host, party, made = await host_with_guests(freeze_time, ACTIVE)
    spies["fail_on"] = 2  # the third guest's refund blows up
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.post(url(party), headers=auth(host), json={"reason": "Something broke"})
    assert r.status_code == 500 and r.json()["code"] == "internal_error"
    async with SessionLocal() as s:
        assert (
            await s.scalars(select(Booking.status).where(Booking.party_id == party.id))
        ).all().count(BookingStatus.cancelled_by_host) == 0
        from app.models.party import Party

        assert (await s.get(Party, party.id)).status == PartyStatus.live  # type: ignore[union-attr]
    assert await strikes(host) == 0  # no strike for a cancel that did not happen


async def test_three_strikes_block_new_drafts_and_submissions(client, freeze_time):
    freeze_time(NOW)
    host = await make_user(strikes=2)
    ok = await client.post(
        "/api/v1/host/parties", headers=auth(host), json={"title": "Still allowed"}
    )
    assert ok.status_code == 201
    async with SessionLocal() as s:
        (await s.get(Profile, host.id)).strikes = 3  # type: ignore[union-attr]
        await s.commit()
    blocked = await client.post(
        "/api/v1/host/parties", headers=auth(host), json={"title": "Not any more"}
    )
    assert blocked.status_code == 403 and blocked.json()["code"] == "host_blocked"
    submit = await client.post(
        f"/api/v1/host/parties/{ok.json()['id']}/submit",
        headers=auth(host),
        json={"declarations": True},
    )
    assert submit.status_code == 403 and submit.json()["code"] == "host_blocked"


async def test_the_third_cancellation_pauses_hosting(client, freeze_time, spies):
    freeze_time(NOW)
    host = await make_user(strikes=2)
    party = await make_party(host, start_at=START)
    await make_booking(party, await make_user())
    r = await client.post(url(party), headers=auth(host), json={"reason": "Third time"})
    assert r.json()["strikes"] == 3
    assert (
        await client.post("/api/v1/host/parties", headers=auth(host), json={"title": "x"})
    ).status_code == 403


# ---------- lifecycle job ----------


async def test_finished_parties_and_their_bookings_are_completed_once(freeze_time):
    freeze_time(NOW)
    host = await make_user()
    over = await make_party(
        host, start_at=NOW - timedelta(hours=6), end_at=NOW - timedelta(minutes=1)
    )
    running = await make_party(
        host, start_at=NOW - timedelta(hours=1), end_at=NOW + timedelta(hours=2)
    )
    cancelled = await make_party(
        host,
        status=PartyStatus.cancelled,
        start_at=NOW - timedelta(hours=6),
        end_at=NOW - timedelta(hours=1),
    )
    attended = await make_booking(
        over,
        await make_user(),
        status=BookingStatus.checked_in,
        checked_in_at=NOW - timedelta(hours=4),
    )
    no_show = await make_booking(over, await make_user(), status=BookingStatus.confirmed)
    unpaid = await make_booking(over, await make_user(), status=BookingStatus.pending_payment)
    still_on = await make_booking(running, await make_user(), status=BookingStatus.confirmed)
    for_cancelled = await make_booking(
        cancelled, await make_user(), status=BookingStatus.cancelled_by_host
    )

    async def run_job() -> int:
        async with SessionLocal() as s:
            n = await complete_finished_parties(s, NOW)
            await s.commit()
            return n

    assert await run_job() == 1
    assert await run_job() == 0  # the second run changes nothing

    async def status_of(b):
        async with SessionLocal() as s:
            return (await s.scalars(select(Booking.status).where(Booking.id == b.id))).one()

    assert (
        await status_of(attended) == BookingStatus.completed
        and await status_of(no_show) == BookingStatus.completed
    )
    assert await status_of(unpaid) == BookingStatus.pending_payment  # not this job's business
    assert await status_of(still_on) == BookingStatus.confirmed
    assert await status_of(for_cancelled) == BookingStatus.cancelled_by_host
    async with SessionLocal() as s:
        from app.models.party import Party

        st = {p.title: p.status for p in (await s.scalars(select(Party))).all()}
        assert (
            st[over.title] == PartyStatus.completed
            and st[running.title] == PartyStatus.live
            and st[cancelled.title] == PartyStatus.cancelled
        )
    attended_row = await status_of(attended)
    assert attended_row == BookingStatus.completed


async def test_a_no_show_has_no_check_in_time(freeze_time):
    freeze_time(NOW)
    host = await make_user()
    over = await make_party(
        host, start_at=NOW - timedelta(hours=6), end_at=NOW - timedelta(minutes=1)
    )
    no_show = await make_booking(over, await make_user(), status=BookingStatus.confirmed)
    async with SessionLocal() as s:
        await complete_finished_parties(s, NOW)
        await s.commit()
    async with SessionLocal() as s:
        row = (await s.scalars(select(Booking).where(Booking.id == no_show.id))).one()
        assert row.status == BookingStatus.completed and row.checked_in_at is None
