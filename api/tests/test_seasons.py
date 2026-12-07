"""City seasons: last month's top 3 in each city win wallet credit, once, if they earned it."""

import uuid
from datetime import UTC, datetime

import pytest
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.enums import NotificationKind, VerificationStatus
from app.models.notification import Notification
from app.models.points import PointReason
from app.models.profile import Profile
from app.models.season import SeasonPrize
from app.services import points, seasons

NOW = datetime(2026, 12, 2, 6, 0, tzinfo=UTC)  # December: November's season is over
IN_NOVEMBER = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def player(city, pts, *, verified=True, username=None):
    user = await make_user(verified=verified, username=username)
    async with SessionLocal() as s:
        p = await s.get(Profile, user.id)
        assert p is not None
        p.city = city
        if not verified:
            p.verification_status = VerificationStatus.none
        await points.add_entry(s, user.id, pts, PointReason.attended, uuid.uuid4(), IN_NOVEMBER)
        await s.commit()
    return user


async def award():
    async with SessionLocal() as s:
        n = await seasons.award_last_month(s, NOW)
        await s.commit()
        return n


async def credit(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).credit_paise  # type: ignore[union-attr]


async def test_the_top_three_verified_people_with_enough_points_win_once(client):
    first = await player("Delhi", 900, username="first")
    cheat = await player("Delhi", 800, verified=False)  # not verified: skipped
    second = await player("delhi", 500)  # the same city, however it is typed
    third = await player("Delhi", 300)
    fourth = await player("Delhi", 200)
    await player("Delhi", 50)  # below the minimum points
    assert await award() == 3
    assert [await credit(u) for u in (first, second, third, fourth, cheat)] == [
        50_000, 30_000, 20_000, 0, 0,
    ]  # fmt: skip
    assert await award() == 0  # paid once, however often the job runs
    async with SessionLocal() as s:
        note = await s.scalar(
            select(Notification).where(
                Notification.user_id == first.id, Notification.kind == NotificationKind.season_prize
            )
        )
        assert note is not None and "Delhi" in note.title and "500" in note.title

    r = await client.get("/api/v1/leaderboard/season?city=Delhi")
    body = r.json()
    assert (body["city"], body["month"], body["last_month"]) == (
        "Delhi",
        "December 2026",
        "November 2026",
    )
    assert [(w["rank"], w["username"]) for w in body["winners"]][0] == (1, "first")
    assert body["prizes"] == [50_000, 30_000, 20_000]
    mine = (await client.get("/api/v1/leaderboard/season", headers=auth(first))).json()
    assert mine["city"] == "Delhi"


async def test_a_city_with_too_few_players_has_no_prizes():
    for pts in (900, 800, 700, 600):
        await player("Goa", pts)
    assert await award() == 0
    async with SessionLocal() as s:
        assert (await s.scalars(select(SeasonPrize))).all() == []


async def test_prizes_are_only_settled_in_the_first_two_days_of_the_new_month():
    """Regression: a city with no winner was re-checked all month, so moving there later won it."""
    for n in range(5):
        await player("Pune", 500 - n)
    async with SessionLocal() as s:
        assert await seasons.award_last_month(s, datetime(2026, 12, 5, tzinfo=UTC)) == 0
    assert await award() == 3  # NOW is inside the window


async def test_a_winner_who_hides_from_the_board_is_not_shown_as_a_winner(client):
    users = [await player("Agra", 500 - n, username=f"agra{n}") for n in range(5)]
    assert await award() == 3
    async with SessionLocal() as s:
        await points.set_hidden(s, users[0].id, True)
        await s.commit()
    body = (await client.get("/api/v1/leaderboard/season?city=Agra")).json()
    assert [w["username"] for w in body["winners"]] == ["agra1", "agra2"]
