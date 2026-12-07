"""City seasons: every month, the top 3 on each city's leaderboard win wallet credit, then the
board starts again from zero. Paid by a job after the month ends (workers/seasons.py), once per
place (the season_prizes keys), only to verified people with real points in a city with enough
players, so a city of two cannot hand out free money."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import false, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import CreditReason, NotificationKind, ProfileStatus, VerificationStatus
from app.models.points import PointEntry, PointsAccount
from app.models.profile import Profile
from app.models.promo import CreditEntry
from app.models.season import SeasonPrize
from app.schemas.points import SeasonOut, SeasonWinner
from app.services.notifications import send_notification
from app.services.offers import rupees
from app.services.point_ledger import IST, window
from app.services.points import _scores
from app.services.profiles import photo_url

PRIZES = (50_000, 30_000, 20_000)  # paise: Rs 500, 300, 200
MIN_POINTS = 100  # a winner went out for real, not one lucky review
MIN_PLAYERS = 5  # people on a city's board that month
# Prizes are settled in the first two days after a month ends (two days, so a server that was
# down still pays). Not later: the board is read by today's city and today's verification, so
# an open-ended check let someone move to a city with no winner yet and take its prize.
PAY_WITHIN = timedelta(days=2)


def _month(start: datetime) -> tuple[str, str]:
    local = start.astimezone(IST)
    return local.strftime("%Y-%m"), local.strftime("%B %Y")


def last_month(now: datetime) -> tuple[datetime, datetime]:
    start, _ = window("month", now)
    assert start is not None
    prev, end = window("month", start - timedelta(seconds=1))
    assert prev is not None and end is not None
    return prev, end


async def _cities(session: AsyncSession, start: datetime, end: datetime) -> list[str]:
    rows = await session.scalars(
        select(func.lower(Profile.city))
        .join(PointEntry, PointEntry.user_id == Profile.user_id)
        .where(Profile.city.is_not(None), PointEntry.earned_at >= start, PointEntry.earned_at < end)
        .distinct()
    )
    return sorted(c.strip() for c in rows.all() if c and c.strip())


async def _ranked(
    session: AsyncSession, city: str, start: datetime, end: datetime
) -> list[tuple[uuid.UUID, int]]:
    s = _scores("all", start, end, city).subquery()
    rows = await session.execute(
        select(s.c.user_id, s.c.score).order_by(s.c.score.desc(), s.c.reached, s.c.user_id)
    )
    return [(u, int(score)) for u, score in rows.all()]


async def award_last_month(session: AsyncSession, now: datetime) -> int:
    """Pay last month's winners in every city not paid yet. Safe to run any number of times."""
    start, end = last_month(now)
    if now >= end + PAY_WITHIN:
        return 0
    key, label = _month(start)
    paid = 0
    for city in await _cities(session, start, end):
        done = await session.scalar(
            select(SeasonPrize.id).where(SeasonPrize.month == key, SeasonPrize.city == city)
        )
        ranked = await _ranked(session, city, start, end)
        if done is not None or len(ranked) < MIN_PLAYERS:
            continue
        verified = set(
            (
                await session.scalars(
                    select(Profile.user_id).where(
                        Profile.user_id.in_([u for u, _ in ranked[:50]]),
                        Profile.verification_status == VerificationStatus.verified,
                    )
                )
            ).all()
        )
        winners = [(u, p) for u, p in ranked if u in verified and p >= MIN_POINTS][: len(PRIZES)]
        for rank, ((user_id, points), prize) in enumerate(zip(winners, PRIZES, strict=False), 1):
            session.add(
                SeasonPrize(
                    month=key, city=city, rank=rank, user_id=user_id, points=points,
                    prize_paise=prize,
                )
            )  # fmt: skip
            await session.execute(
                update(Profile)
                .where(Profile.user_id == user_id)
                .values(credit_paise=Profile.credit_paise + prize)
            )
            session.add(
                CreditEntry(
                    user_id=user_id, delta_paise=prize, reason=CreditReason.admin_grant,
                    note=f"City season: #{rank} in {city.title()}, {label}"[:120],
                )
            )  # fmt: skip
            await send_notification(
                session, user_id, NotificationKind.season_prize,
                {"amount": rupees(prize), "rank": rank, "city": city.title(), "month": label},
            )  # fmt: skip
            paid += 1
        await session.flush()
    return paid


async def season(
    session: AsyncSession, city: str | None, viewer: uuid.UUID | None, now: datetime
) -> SeasonOut:
    """This month's season for a city (the viewer's own when none is given) and last month's
    winners there."""
    if not (city and city.strip()) and viewer is not None:
        city = await session.scalar(select(Profile.city).where(Profile.user_id == viewer))
    city = city.strip().lower() if city and city.strip() else None
    start, ends_at = window("month", now)
    assert start is not None and ends_at is not None
    prev, _ = last_month(now)
    winners: list[SeasonWinner] = []
    players = 0
    if city:
        players = len(await _ranked(session, city, start, ends_at))
        rows = await session.execute(
            select(SeasonPrize, Profile)
            .join(Profile, Profile.user_id == SeasonPrize.user_id)
            .outerjoin(PointsAccount, PointsAccount.user_id == SeasonPrize.user_id)
            .where(
                SeasonPrize.month == _month(prev)[0],
                SeasonPrize.city == city,
                # the same rule as the live board: not shown once hidden, suspended or deleted
                Profile.status == ProfileStatus.active,
                or_(PointsAccount.hidden.is_(None), PointsAccount.hidden == false()),
            )
            .order_by(SeasonPrize.rank)
        )
        winners = [
            SeasonWinner(
                rank=w.rank,
                username=p.username,
                photo_url=photo_url(p),
                points=w.points,
                prize_paise=w.prize_paise,
            )  # fmt: skip
            for w, p in rows.all()
        ]
    return SeasonOut(
        city=city.title() if city else None, month=_month(start)[1], ends_at=ends_at,
        prizes=list(PRIZES), min_points=MIN_POINTS, min_players=MIN_PLAYERS, players=players,
        last_month=_month(prev)[1], winners=winners,
    )  # fmt: skip
