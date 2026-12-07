from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    ProfileStatus,
    ReviewRole,
    VerificationStatus,
)
from app.models.profile import Profile
from app.models.review import Review

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
BASE = "/api/v1"


async def review(party, author, subject, stars, text, role=ReviewRole.guest_to_host, at=None):
    async with SessionLocal() as s:
        s.add(
            Review(
                party_id=party.id,
                author_id=author.id,
                subject_id=subject.id,
                role=role,
                stars=stars,
                text=text,
                **({"created_at": at} if at else {}),
            )  # fmt: skip
        )
        await s.commit()


async def test_a_profile_lists_its_reviews_newest_first_with_safe_author_details(
    client, freeze_time
):
    freeze_time(NOW)
    host = await make_user(username="the_host")
    party = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=3),
        end_at=NOW - timedelta(days=2),
    )
    people = [await make_user() for _ in range(3)]
    for i, who in enumerate(people):
        await review(party, who, host, 5 - i, f"note {i}", at=NOW - timedelta(days=i))
    r = await client.get(f"{BASE}/u/the_host/reviews")
    assert r.status_code == 200
    items = r.json()["items"]
    assert [x["text"] for x in items] == ["note 0", "note 1", "note 2"]
    assert items[0]["party_title"] == party.title and items[0]["author_first_name"] == "User"
    for secret in ("@example.com", "dob", "email", "phone", "full_name"):
        assert secret not in r.text  # first name and photo only
    first = (await client.get(f"{BASE}/u/the_host/reviews?limit=2")).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    rest = (
        await client.get(f"{BASE}/u/the_host/reviews?limit=2&cursor={first['next_cursor']}")
    ).json()
    assert [x["text"] for x in rest["items"]] == ["note 2"] and rest["next_cursor"] is None


async def test_reviews_by_suspended_authors_and_of_unknown_or_suspended_people_are_hidden(
    client, freeze_time
):
    freeze_time(NOW)
    host, good, bad = await make_user(username="hosty"), await make_user(), await make_user()
    party = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=3),
        end_at=NOW - timedelta(days=2),
    )
    await review(party, good, host, 5, "lovely")
    await review(party, bad, host, 1, "spam")
    async with SessionLocal() as s:
        (await s.get(Profile, bad.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        await s.commit()
    items = (await client.get(f"{BASE}/u/hosty/reviews")).json()["items"]
    assert [x["text"] for x in items] == ["lovely"]
    assert (await client.get(f"{BASE}/u/nobody_here/reviews")).status_code == 404
    async with SessionLocal() as s:
        (await s.get(Profile, host.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        await s.commit()
    assert (await client.get(f"{BASE}/u/hosty/reviews")).status_code == 404


async def test_a_bad_cursor_is_a_clean_422(client):
    await make_user(username="someone")
    assert (await client.get(f"{BASE}/u/someone/reviews?cursor=not-a-cursor")).status_code == 422


async def test_the_host_sees_each_guests_track_record(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    veteran, newcomer = await make_user(verified=True), await make_user()
    past = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=30),
        end_at=NOW - timedelta(days=29, hours=20),
    )
    for _ in range(3):
        await make_booking(
            past, veteran, status=BookingStatus.completed, checked_in_at=NOW - timedelta(days=30)
        )
        past = await make_party(
            host,
            status=PartyStatus.completed,
            start_at=NOW - timedelta(days=30),
            end_at=NOW - timedelta(days=29, hours=20),
        )
    await make_booking(past, veteran, status=BookingStatus.completed)  # paid, never scanned
    async with SessionLocal() as s:
        for p in (await s.scalars(select(Profile).where(Profile.user_id == veteran.id))).all():
            p.rating_avg, p.rating_count = 4.6, 5
        await s.commit()
    coming = await make_party(host, start_at=NOW + timedelta(days=2))
    await make_booking(coming, veteran, status=BookingStatus.requested)
    await make_booking(coming, newcomer, status=BookingStatus.requested)
    guests = (
        await client.get(f"{BASE}/host/parties/{coming.id}/guests", headers=auth(host))
    ).json()["guests"]
    stats = {g["stats"]["attended"]: g["stats"] for g in guests}
    assert (
        stats[3]["missed"] == 1 and stats[3]["rating_avg"] == 4.6 and stats[3]["verified"] is True
    )
    assert stats[0] == {
        "attended": 0,
        "missed": 0,
        "rating_avg": 0.0,
        "rating_count": 0,
        "verified": False,
        "member_since": 2026,
    }


async def test_history_older_than_a_year_does_not_count(client, freeze_time):
    host, guest = await make_user(), await make_user()
    freeze_time(NOW - timedelta(days=400))
    old = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=401),
        end_at=NOW - timedelta(days=400, hours=20),
    )
    await make_booking(
        old, guest, status=BookingStatus.completed, checked_in_at=NOW - timedelta(days=401)
    )
    freeze_time(NOW)
    coming = await make_party(host, start_at=NOW + timedelta(days=2))
    await make_booking(coming, guest, status=BookingStatus.requested)
    (g,) = (await client.get(f"{BASE}/host/parties/{coming.id}/guests", headers=auth(host))).json()[
        "guests"
    ]
    assert g["stats"]["attended"] == 0
    assert VerificationStatus.none  # the stats never expose anything beyond the listed fields
    assert set(g["stats"]) == {
        "attended",
        "missed",
        "rating_avg",
        "rating_count",
        "verified",
        "member_since",
    }


async def test_reviews_of_a_guest_do_not_say_which_parties_they_went_to(client, freeze_time):
    """Regression: a guest's public reviews listed the titles of the parties they attended."""
    freeze_time(NOW)
    host, guest = await make_user(), await make_user(username="private_guest")
    party = await make_party(host, status=PartyStatus.completed, title="Sober Social",
                             start_at=NOW - timedelta(days=3), end_at=NOW - timedelta(days=2))  # fmt: skip
    await review(party, host, guest, 5, "lovely guest", role=ReviewRole.host_to_guest)
    r = await client.get(f"{BASE}/u/private_guest/reviews")
    assert r.json()["items"][0]["party_title"] is None and "Sober Social" not in r.text
