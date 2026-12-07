import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, Role
from app.models.notification import Notification
from app.services.notifications import render, send_notification
from app.workers.reminders import send_reminders

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
K = NotificationKind


async def count(user=None) -> int:
    async with SessionLocal() as s:
        q = select(func.count()).select_from(Notification)
        if user is not None:
            q = q.where(Notification.user_id == user.id)
        return (await s.execute(q)).scalar_one()


# ---------- sending ----------


def test_every_kind_has_a_template_and_missing_data_renders_blank():
    for kind in K:
        title, body = render(kind, {})
        assert title and body, kind
    t, b = render(
        K.listing_rejected, {"title": "Lo-fi night", "reason": "Photos look like stock images"}
    )
    assert (t, b) == ("Your listing needs changes", "Lo-fi night: Photos look like stock images")
    assert (
        render(K.booking_request, {"title": "Quiz"})[1] == "asked to join Quiz."
    )  # no name: blank, no crash
    assert len(render(K.listing_rejected, {"title": "x" * 300, "reason": "y" * 900})[1]) <= 500


async def test_send_notification_writes_a_row_in_the_callers_transaction():
    user = await make_user()
    async with SessionLocal() as s:
        assert (
            await send_notification(s, user.id, K.booking_confirmed, {"title": "Quiz night"})
            is True
        )
        await s.commit()
    async with SessionLocal() as s:
        n = (await s.scalars(select(Notification))).one()
        assert (n.title, n.kind, n.read_at, n.data) == (
            "You're in!",
            K.booking_confirmed,
            None,
            {"title": "Quiz night"},
        )
        assert "Quiz night" in n.body


async def test_a_rolled_back_transaction_sends_nothing():
    user = await make_user()
    async with SessionLocal() as s:
        await send_notification(s, user.id, K.booking_confirmed, {"title": "x"})
        await s.rollback()  # the thing it announced did not happen
    assert await count() == 0


async def test_the_same_thing_is_announced_to_a_person_only_once_when_a_ref_is_given():
    user, other = await make_user(), await make_user()
    ref = uuid.uuid4()
    async with SessionLocal() as s:
        assert (
            await send_notification(s, user.id, K.party_reminder, {"title": "x"}, ref_id=ref)
            is True
        )
        assert (
            await send_notification(s, user.id, K.party_reminder, {"title": "x"}, ref_id=ref)
            is False
        )
        assert (
            await send_notification(s, other.id, K.party_reminder, {"title": "x"}, ref_id=ref)
            is True
        )  # another person
        assert (
            await send_notification(s, user.id, K.rating_request, {"title": "x"}, ref_id=ref)
            is True
        )  # another kind
        assert (
            await send_notification(
                s, user.id, K.party_reminder, {"title": "x"}, ref_id=uuid.uuid4()
            )
            is True
        )  # another thing
        await s.commit()
    assert await count() == 4


async def test_without_a_ref_the_same_message_can_repeat():
    user = await make_user()
    async with SessionLocal() as s:
        for _ in range(3):
            assert await send_notification(s, user.id, K.booking_cancelled, {"title": "x"}) is True
        await s.commit()
    assert await count(user) == 3


# ---------- the inbox ----------


async def seed(user, n):
    async with SessionLocal() as s:
        for i in range(n):
            s.add(
                Notification(
                    user_id=user.id,
                    kind=K.booking_confirmed,
                    title=f"T{i:02d}",
                    body="b",
                    created_at=NOW + timedelta(minutes=i),
                )
            )
        await s.commit()


async def test_the_inbox_is_newest_first_paged_and_counts_unread(client):
    user = await make_user()
    await seed(user, 25)
    first = (
        await client.get("/api/v1/me/notifications", headers=auth(user), params={"limit": 10})
    ).json()
    assert [i["title"] for i in first["items"]] == [f"T{i:02d}" for i in range(24, 14, -1)]
    assert first["unread"] == 25 and first["next_cursor"]
    second = (
        await client.get(
            "/api/v1/me/notifications",
            headers=auth(user),
            params={"limit": 10, "cursor": first["next_cursor"]},
        )
    ).json()
    third = (
        await client.get(
            "/api/v1/me/notifications",
            headers=auth(user),
            params={"limit": 10, "cursor": second["next_cursor"]},
        )
    ).json()
    seen = [i["title"] for page in (first, second, third) for i in page["items"]]
    assert seen == [f"T{i:02d}" for i in range(24, -1, -1)] and third["next_cursor"] is None


async def test_people_only_see_and_change_their_own_notifications(client):
    me, other = await make_user(), await make_user()
    await seed(me, 2)
    await seed(other, 3)
    mine = (await client.get("/api/v1/me/notifications", headers=auth(me))).json()
    assert len(mine["items"]) == 2 and mine["unread"] == 2
    theirs = (await client.get("/api/v1/me/notifications", headers=auth(other))).json()["items"]
    r = await client.post(
        "/api/v1/me/notifications/read", headers=auth(me), json={"ids": [theirs[0]["id"]]}
    )
    assert r.status_code == 204  # accepted, but it touched nothing of theirs
    assert (await client.get("/api/v1/me/notifications", headers=auth(other))).json()["unread"] == 3
    assert (await client.get("/api/v1/me/notifications")).status_code == 401
    assert (await client.post("/api/v1/me/notifications/read", json={})).status_code == 401


async def test_marking_some_or_all_as_read(client):
    user = await make_user()
    await seed(user, 4)
    items = (await client.get("/api/v1/me/notifications", headers=auth(user))).json()["items"]
    await client.post(
        "/api/v1/me/notifications/read",
        headers=auth(user),
        json={"ids": [items[0]["id"], items[1]["id"]]},
    )
    page = (await client.get("/api/v1/me/notifications", headers=auth(user))).json()
    assert page["unread"] == 2 and [i["read"] for i in page["items"]] == [True, True, False, False]
    await client.post("/api/v1/me/notifications/read", headers=auth(user), json={})
    assert (await client.get("/api/v1/me/notifications", headers=auth(user))).json()["unread"] == 0


async def test_inbox_input_is_validated(client):
    user = await make_user()
    assert (
        await client.get("/api/v1/me/notifications", headers=auth(user), params={"cursor": "junk"})
    ).json()["code"] == "invalid_cursor"
    assert (
        await client.get("/api/v1/me/notifications", headers=auth(user), params={"limit": 0})
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/me/notifications/read", headers=auth(user), json={"ids": ["nope"]}
        )
    ).status_code == 422


# ---------- reminders and rating requests ----------


async def run(now=NOW):
    async with SessionLocal() as s:
        out = await send_reminders(s, now)
        await s.commit()
    return out


async def kinds(user):
    async with SessionLocal() as s:
        return sorted(
            n.kind.value
            for n in (
                await s.scalars(select(Notification).where(Notification.user_id == user.id))
            ).all()
        )


async def test_confirmed_guests_get_one_reminder_a_day_ahead():
    host, guest, unpaid, late = (
        await make_user(),
        await make_user(),
        await make_user(),
        await make_user(),
    )
    soon = await make_party(host, start_at=NOW + timedelta(hours=23))
    await make_booking(soon, guest, status=BookingStatus.confirmed)
    await make_booking(soon, unpaid, status=BookingStatus.pending_payment)
    far = await make_party(host, start_at=NOW + timedelta(hours=25))
    await make_booking(far, late, status=BookingStatus.confirmed)
    assert (await run())["reminders"] == 1
    assert (await run())["reminders"] == 0  # running again sends nothing new
    assert (
        await kinds(guest) == ["party_reminder"]
        and await kinds(unpaid) == []
        and await kinds(late) == []
    )
    assert (await run(NOW + timedelta(hours=2)))[
        "reminders"
    ] == 1  # now the later party is inside the day


async def test_a_second_run_does_not_even_try_the_old_sends(monkeypatch):
    """Regression: every run retried every past send, each a failed insert in one transaction."""
    from app.workers import reminders

    host, guest = await make_user(), await make_user()
    await make_booking(await make_party(host, start_at=NOW + timedelta(hours=5)), guest)
    over = await make_party(
        host, status=PartyStatus.completed, start_at=NOW - timedelta(hours=8),
        end_at=NOW - timedelta(hours=3),
    )  # fmt: skip
    await make_booking(over, guest, status=BookingStatus.completed, checked_in_at=NOW)
    await run()
    calls = []
    real = reminders.send_notification

    async def spy(session, user_id, kind, data, ref_id=None):  # type: ignore[no-untyped-def]
        calls.append(kind)
        return await real(session, user_id, kind, data, ref_id)

    monkeypatch.setattr(reminders, "send_notification", spy)
    assert await run() == {"reminders": 0, "rating_requests": 0} and calls == []


async def test_reminders_skip_parties_that_have_started_or_are_not_live():
    host, guest = await make_user(), await make_user()
    started = await make_party(
        host, start_at=NOW - timedelta(minutes=1), end_at=NOW + timedelta(hours=3)
    )
    await make_booking(started, guest, status=BookingStatus.confirmed)
    cancelled = await make_party(
        host, status=PartyStatus.cancelled, start_at=NOW + timedelta(hours=5)
    )
    await make_booking(cancelled, guest, status=BookingStatus.confirmed)
    assert (await run())["reminders"] == 0


async def test_rating_requests_go_to_the_host_and_guests_who_came():
    host, came, no_show = await make_user(), await make_user(), await make_user()
    over = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(hours=8),
        end_at=NOW - timedelta(hours=3),
    )
    await make_booking(
        over, came, status=BookingStatus.completed, checked_in_at=NOW - timedelta(hours=7)
    )
    await make_booking(over, no_show, status=BookingStatus.completed)
    assert (await run())["rating_requests"] == 2  # the host and the guest who checked in
    assert (await run())["rating_requests"] == 0
    assert (
        await kinds(host) == ["rating_request"]
        and await kinds(came) == ["rating_request"]
        and await kinds(no_show) == []
    )


@pytest.mark.parametrize(
    "ended_ago,expected",
    [
        (timedelta(hours=1, minutes=59), 0),
        (timedelta(hours=2), 2),
        (timedelta(days=14), 2),
        (timedelta(days=14, seconds=1), 0),
    ],
)
async def test_rating_requests_only_in_the_review_window(ended_ago, expected):
    host, guest = await make_user(), await make_user()
    party = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - ended_ago - timedelta(hours=4),
        end_at=NOW - ended_ago,
    )
    await make_booking(
        party,
        guest,
        status=BookingStatus.completed,
        checked_in_at=NOW - ended_ago - timedelta(hours=3),
    )
    assert (await run())["rating_requests"] == expected


async def test_a_party_nobody_came_to_asks_nobody():
    host = await make_user()
    await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(hours=8),
        end_at=NOW - timedelta(hours=3),
    )
    assert (await run())["rating_requests"] == 0


# ---------- listing decisions notify the host ----------


async def test_approving_or_rejecting_a_listing_tells_the_host_and_is_audited(client):
    from app.models.audit import AuditLog

    admin = await make_user(role=Role.admin)
    host_a, host_b = await make_user(), await make_user()
    a = await make_party(host_a, status=PartyStatus.in_review, title="Lo-fi night")
    b = await make_party(host_b, status=PartyStatus.in_review, title="Techno cave")
    assert (
        await client.post(f"/api/v1/admin/parties/{a.id}/approve", headers=auth(admin))
    ).status_code == 200
    r = await client.post(
        f"/api/v1/admin/parties/{b.id}/reject",
        headers=auth(admin),
        json={"reason": "Photos look like stock images"},
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        na = (await s.scalars(select(Notification).where(Notification.user_id == host_a.id))).one()
        nb = (await s.scalars(select(Notification).where(Notification.user_id == host_b.id))).one()
        assert (na.kind, na.body) == (
            K.listing_approved,
            "Lo-fi night was approved and is now live.",
        )
        assert nb.kind == K.listing_rejected and "stock images" in nb.body
        actions = sorted(a.action for a in (await s.scalars(select(AuditLog))).all())
        assert actions == ["party.approve", "party.reject"]
