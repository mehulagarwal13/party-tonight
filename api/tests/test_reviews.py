import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.models.enums import BookingStatus, PartyStatus, ReportStatus, ReviewRole
from app.models.profile import Profile
from app.models.review import Report, Review
from app.services.reviews import has_open_report

START = datetime(2026, 12, 20, 14, 0, tzinfo=UTC)
END = START + timedelta(hours=4)
AFTER = END + timedelta(hours=1)


async def world(freeze_time, *, now=AFTER, status=PartyStatus.completed):
    freeze_time(now)
    host = await make_user(username="hosty")
    party = await make_party(host, status=status, start_at=START, end_at=END)
    guest = await make_user(username="guesty")
    await make_booking(
        party, guest, status=BookingStatus.completed, checked_in_at=START + timedelta(minutes=20)
    )
    return host, party, guest


def body(party, subject, stars=5, text="Lovely"):
    return {"party_id": str(party.id), "subject": subject, "stars": stars, "text": text}


async def rating(user):
    async with SessionLocal() as s:
        p = await s.get(Profile, user.id)
        return p.rating_avg, p.rating_count  # type: ignore[union-attr]


async def test_a_host_rates_a_guest_who_came_and_the_rating_updates(client, freeze_time):
    host, party, guest = await world(freeze_time)
    r = await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty", 4))
    assert (
        r.status_code == 201
        and r.json()["subject_rating_avg"] == 4.0
        and r.json()["subject_rating_count"] == 1
    )
    assert await rating(guest) == (4.0, 1)
    async with SessionLocal() as s:
        row = (await s.scalars(select(Review))).one()
        assert (
            row.role == ReviewRole.host_to_guest
            and row.author_id == host.id
            and row.subject_id == guest.id
        )


async def test_a_guest_rates_the_host_after_being_there(client, freeze_time):
    host, party, guest = await world(freeze_time)
    r = await client.post(
        "/api/v1/reviews", headers=auth(guest), json=body(party, "hosty", 5, "Great host")
    )
    assert r.status_code == 201 and await rating(host) == (5.0, 1)
    async with SessionLocal() as s:
        assert (await s.scalars(select(Review))).one().role == ReviewRole.guest_to_host


async def test_the_average_is_computed_over_all_reviews(client, freeze_time):
    host, party, _ = await world(freeze_time)
    for stars in (5, 4, 2):
        g = await make_user()
        await make_booking(party, g, status=BookingStatus.checked_in, checked_in_at=START)
        async with SessionLocal() as s:
            username = (await s.get(Profile, g.id)).username  # type: ignore[union-attr]
        assert (
            await client.post("/api/v1/reviews", headers=auth(g), json=body(party, "hosty", stars))
        ).status_code == 201
        assert username
    assert await rating(host) == (3.67, 3)  # (5 + 4 + 2) / 3


async def test_one_review_per_person_and_party(client, freeze_time):
    host, party, guest = await world(freeze_time)
    assert (
        await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty", 5))
    ).status_code == 201
    again = await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty", 1))
    assert again.status_code == 409 and again.json()["code"] == "already_reviewed"
    assert await rating(guest) == (5.0, 1)  # the second attempt changed nothing


async def test_the_database_itself_refuses_a_second_review(freeze_time):
    host, party, guest = await world(freeze_time)
    async with SessionLocal() as s:
        for _ in range(2):
            s.add(
                Review(
                    party_id=party.id,
                    author_id=host.id,
                    subject_id=guest.id,
                    role=ReviewRole.host_to_guest,
                    stars=3,
                )
            )
        with pytest.raises(IntegrityError):
            await s.flush()


async def test_reviews_open_at_the_end_and_close_after_two_weeks(client, freeze_time):
    host, party, _ = await world(
        freeze_time, now=END - timedelta(minutes=1), status=PartyStatus.live
    )
    early = await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty"))
    assert early.status_code == 409 and early.json()["code"] == "too_early"
    freeze_time(END)
    assert (
        await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty"))
    ).status_code == 201
    other = await make_user(username="lateguy")
    await make_booking(party, other, status=BookingStatus.completed, checked_in_at=START)
    freeze_time(END + timedelta(days=14, seconds=1))
    late = await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "lateguy"))
    assert late.status_code == 409 and late.json()["code"] == "review_window_closed"


async def test_only_people_who_were_there_can_review(client, freeze_time):
    host, party, guest = await world(freeze_time)
    no_show = await make_user(username="noshow")
    await make_booking(party, no_show, status=BookingStatus.completed)  # booked, never checked in
    stranger = await make_user(username="stranger")
    unpaid = await make_user(username="unpaid")
    await make_booking(party, unpaid, status=BookingStatus.confirmed)

    async def post(who, subject):
        return await client.post("/api/v1/reviews", headers=auth(who), json=body(party, subject))

    assert (
        await post(host, "noshow")
    ).status_code == 403  # host cannot rate someone who did not come
    assert (await post(host, "stranger")).status_code == 403
    assert (await post(no_show, "hosty")).status_code == 403  # a no-show cannot rate the host
    assert (await post(unpaid, "hosty")).status_code == 403
    assert (await post(stranger, "hosty")).status_code == 403
    assert (await post(guest, "noshow")).status_code == 403  # guests may only rate the host
    async with SessionLocal() as s:
        assert (await s.scalars(select(Review))).all() == []


async def test_no_self_review_unknown_people_and_bad_input(client, freeze_time):
    host, party, guest = await world(freeze_time)
    assert (
        await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "hosty"))
    ).status_code == 422
    assert (
        await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "nobody1"))
    ).status_code == 404
    for bad in ({"stars": 0}, {"stars": 6}, {"text": "x" * 501}):
        r = await client.post(
            "/api/v1/reviews", headers=auth(host), json={**body(party, "guesty"), **bad}
        )
        assert r.status_code == 422, bad
    ghost = {**body(party, "guesty"), "party_id": str(uuid.uuid4())}
    assert (await client.post("/api/v1/reviews", headers=auth(host), json=ghost)).status_code == 404
    assert (await client.post("/api/v1/reviews", json=body(party, "guesty"))).status_code == 401


async def test_a_cancelled_party_cannot_be_reviewed(client, freeze_time):
    host, party, _ = await world(freeze_time, status=PartyStatus.cancelled)
    assert (
        await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty"))
    ).status_code == 404


async def test_reviewable_guests_lists_who_came_and_is_not_yet_rated(client, freeze_time):
    host, party, guest = await world(freeze_time)
    no_show = await make_user(username="noshow")
    await make_booking(party, no_show, status=BookingStatus.completed)
    url = f"/api/v1/host/parties/{party.id}/reviewable-guests"
    rows = (await client.get(url, headers=auth(host))).json()
    assert rows == [
        {"username": "guesty", "first_name": "User", "photo_url": None}
    ]  # exactly these fields
    await client.post("/api/v1/reviews", headers=auth(host), json=body(party, "guesty"))
    assert (await client.get(url, headers=auth(host))).json() == []
    assert (await client.get(url, headers=auth(await make_user()))).status_code == 404
    assert (await client.get(url)).status_code == 401


# ---------- reports ----------


async def test_a_report_during_the_party_is_urgent(client, freeze_time):
    host, party, guest = await world(
        freeze_time, now=START + timedelta(hours=1), status=PartyStatus.live
    )
    r = await client.post(
        "/api/v1/reports",
        headers=auth(guest),
        json={
            "party_id": str(party.id),
            "subject": "hosty",
            "category": "safety",
            "details": "Feels unsafe",
        },
    )
    assert r.status_code == 201 and r.json()["urgent"] is True and r.json()["status"] == "open"
    freeze_time(END + timedelta(hours=2))  # still inside the two-hour tail
    assert (
        await client.post(
            "/api/v1/reports",
            headers=auth(guest),
            json={"party_id": str(party.id), "category": "other"},
        )
    ).json()["urgent"] is True
    freeze_time(END + timedelta(hours=2, seconds=1))
    assert (
        await client.post(
            "/api/v1/reports",
            headers=auth(guest),
            json={"party_id": str(party.id), "category": "other"},
        )
    ).json()["urgent"] is False
    freeze_time(START - timedelta(hours=1))
    assert (
        await client.post(
            "/api/v1/reports",
            headers=auth(guest),
            json={"party_id": str(party.id), "category": "fake_listing"},
        )
    ).json()["urgent"] is False


async def test_report_rules(client, freeze_time):
    host, party, guest = await world(freeze_time)

    async def post(who, payload):
        return await client.post("/api/v1/reports", headers=auth(who), json=payload)

    assert (
        await post(guest, {"category": "other"})
    ).status_code == 422  # needs a party or a person
    assert (
        await post(guest, {"subject": "guesty", "category": "other"})
    ).status_code == 422  # not yourself
    assert (await post(guest, {"subject": "nobody1", "category": "other"})).status_code == 404
    assert (
        await post(guest, {"party_id": str(uuid.uuid4()), "category": "other"})
    ).status_code == 404
    assert (await post(guest, {"party_id": str(party.id), "category": "rude"})).status_code == 422
    assert (
        await post(guest, {"party_id": str(party.id), "category": "other", "details": "x" * 1001})
    ).status_code == 422
    assert (
        await client.post("/api/v1/reports", json={"party_id": str(party.id), "category": "other"})
    ).status_code == 401
    ok = await post(guest, {"subject": "hosty", "category": "harassment"})  # a person alone is fine
    assert ok.status_code == 201


async def test_reports_are_rate_limited_per_person(client, freeze_time):
    _, party, guest = await world(freeze_time)
    for _ in range(10):
        assert (
            await client.post(
                "/api/v1/reports",
                headers=auth(guest),
                json={"party_id": str(party.id), "category": "other"},
            )
        ).status_code == 201
    r = await client.post(
        "/api/v1/reports",
        headers=auth(guest),
        json={"party_id": str(party.id), "category": "other"},
    )
    assert r.status_code == 429


async def test_an_open_report_is_visible_to_the_payout_check(client, freeze_time):
    host, party, guest = await world(freeze_time)
    async with SessionLocal() as s:
        assert await has_open_report(s, party.id) is False
    await client.post(
        "/api/v1/reports",
        headers=auth(guest),
        json={"party_id": str(party.id), "category": "safety"},
    )
    async with SessionLocal() as s:
        assert await has_open_report(s, party.id) is True
        for report in (await s.scalars(select(Report))).all():
            report.status = ReportStatus.resolved
        await s.commit()
    async with SessionLocal() as s:
        assert await has_open_report(s, party.id) is False  # resolving the report releases the hold


async def test_a_guest_can_rate_the_host_once_after_coming(client, freeze_time):
    from datetime import UTC, datetime, timedelta

    from factories.bookings import make_booking
    from factories.parties import make_party
    from factories.users import auth, make_user

    from app.models.enums import BookingStatus, PartyStatus

    end = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
    freeze_time(end + timedelta(hours=3))
    host, guest, absent = await make_user(), await make_user(), await make_user()
    party = await make_party(
        host, status=PartyStatus.completed, start_at=end - timedelta(hours=4), end_at=end
    )
    mine = await make_booking(
        party, guest, status=BookingStatus.completed, checked_in_at=end - timedelta(hours=3)
    )
    no_show = await make_booking(party, absent, status=BookingStatus.completed)
    detail = (await client.get(f"/api/v1/me/bookings/{mine.id}", headers=auth(guest))).json()
    assert detail["can_review_host"] is True and detail["host_username"]
    skipped = (await client.get(f"/api/v1/me/bookings/{no_show.id}", headers=auth(absent))).json()
    assert skipped["can_review_host"] is False  # did not come
    r = await client.post(
        "/api/v1/reviews",
        headers=auth(guest),
        json={"party_id": str(party.id), "subject": detail["host_username"], "stars": 5},
    )
    assert r.status_code in (200, 201)
    again = (await client.get(f"/api/v1/me/bookings/{mine.id}", headers=auth(guest))).json()
    assert again["can_review_host"] is False  # already rated
    freeze_time(end + timedelta(days=15))
    assert (await client.get(f"/api/v1/me/bookings/{mine.id}", headers=auth(guest))).json()[
        "can_review_host"
    ] is False  # the window closed
