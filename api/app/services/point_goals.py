"""Going-out streaks and monthly quests: bonus points on top of the basic awards.

Both are read from the ledger (the `attended`, `host_guests`, `referral_referrer` and `review`
entries), so they follow the same rules as the basic points (a refunded or cancelled party never
counted) and an entry our team revoked counts for nothing here either. Quest progress is computed,
never stored; only the bonus is an entry, and its unique key makes it once per month.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.points import PointEntry, PointReason
from app.schemas.points import BadgeOut, QuestOut, StreakOut
from app.services.point_ledger import IST, add_entry, window

STREAK_BONUS = {2: 10, 4: 25, 8: 60}  # weeks in a row -> bonus points


@dataclass(frozen=True)
class Quest:
    key: str
    title: str
    text: str
    reason: PointReason  # the entries that count towards it
    target: int
    bonus: int


QUESTS = (
    Quest("go_out", "two nights out", "go to 2 parties this month", PointReason.attended, 2, 20),
    Quest(
        "host", "host with the most", "host a party guests actually come to",
        PointReason.host_guests, 1, 30,
    ),
    Quest(
        "invite", "bring a friend", "invite a friend who goes to their first party",
        PointReason.referral_referrer, 1, 40,
    ),
    Quest("review", "say something nice", "write 3 reviews this month", PointReason.review, 3, 15),
)  # fmt: skip


# Badges are kept for good: the same entries as quests, counted over all time. A revoked entry
# counts for nothing, so a badge earned by a refunded party can disappear again.
R = PointReason
BADGES = (
    Quest("first_night", "first night out", "go to your first party", R.first_attended, 1, 0),
    Quest("regular", "regular", "go to 5 parties", R.attended, 5, 0),
    Quest("party_animal", "party animal", "go to 25 parties", R.attended, 25, 0),
    Quest("host_debut", "host debut", "host a party people come to", R.host_party, 1, 0),
    Quest("super_host", "super host", "host 10 parties people come to", R.host_party, 10, 0),
    Quest("critic", "critic", "write 10 reviews", R.review, 10, 0),
    Quest("connector", "connector", "bring 3 new friends out", R.referral_referrer, 3, 0),
    Quest("on_a_roll", "on a roll", "go out 2 weeks in a row", R.streak, 1, 0),
    Quest("quest_master", "quest master", "finish 5 monthly quests", R.quest, 5, 0),
)  # fmt: skip


def _not_revoked() -> ColumnElement[bool]:
    taken_back = aliased(PointEntry)
    return ~exists().where(
        taken_back.reason == PointReason.revoked, taken_back.ref_id == PointEntry.id
    )


def week_index(when: datetime) -> int:
    """Weeks (Monday to Sunday, India's time) counted from a fixed start: neighbours differ by 1."""
    return (when.astimezone(IST).date().toordinal() - 1) // 7


def week_key(index: int) -> str:
    year, week, _ = date.fromordinal(index * 7 + 1).isocalendar()
    return f"{year}-W{week:02d}"


def milestones(weeks: set[int]) -> list[tuple[int, int]]:
    """(week, length) each time a run of consecutive weeks reaches a bonus length."""
    out: list[tuple[int, int]] = []
    run, prev = 0, None
    for w in sorted(weeks):
        run = run + 1 if prev == w - 1 else 1
        if run in STREAK_BONUS:
            out.append((w, run))
        prev = w
    return out


def current_streak(weeks: set[int], now: datetime) -> int:
    """The run that includes this week, or last week (the week is not over yet: no punishment)."""
    w = week_index(now)
    if w not in weeks:
        w -= 1
    n = 0
    while w in weeks:
        n, w = n + 1, w - 1
    return n


async def weeks_of(session: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, set[int]]:
    rows = await session.execute(
        select(PointEntry.user_id, PointEntry.earned_at).where(
            PointEntry.user_id.in_(user_ids),
            PointEntry.reason == PointReason.attended,
            _not_revoked(),
        )
    )
    out: dict[uuid.UUID, set[int]] = {u: set() for u in user_ids}
    for user_id, when in rows.all():
        out[user_id].add(week_index(when))
    return out


def _ref(*parts: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, "project-party:" + ":".join(parts))


async def award_streaks(session: AsyncSession, now: datetime, limit: int = 2000) -> int:
    """A bonus for 2, 4 and 8 weeks in a row, once per milestone week. Looks at people who went
    to a party lately but reads their whole history, so a run is never cut short."""
    recent = (
        await session.scalars(
            select(PointEntry.user_id)
            .where(
                PointEntry.reason == PointReason.attended,
                PointEntry.earned_at >= now - timedelta(days=14),
            )
            .distinct()
            .limit(limit)
        )
    ).all()
    added = 0
    for user_id, weeks in (await weeks_of(session, list(recent))).items():
        for week, length in milestones(weeks):
            start = date.fromordinal(week * 7 + 1)
            began = datetime(start.year, start.month, start.day, tzinfo=IST)
            added += await add_entry(
                session, user_id, STREAK_BONUS[length], PointReason.streak,
                _ref("streak", week_key(week)), began, f"{length} weeks in a row",
            )  # fmt: skip
    return added


async def award_quests(session: AsyncSession, now: datetime, limit: int = 2000) -> int:
    """A bonus for each quest finished in a calendar month (this one, and last one for anyone who
    finished in its final minutes), once per quest and month."""
    added = 0
    this_start, _ = window("month", now)
    assert this_start is not None
    for anchor in (now, this_start - timedelta(days=1)):
        start, end = window("month", anchor)
        assert start is not None and end is not None
        month = start.astimezone(IST).strftime("%Y-%m")
        for q in QUESTS:
            ref = _ref("quest", q.key, month)
            done = aliased(PointEntry)
            rows = (
                await session.execute(
                    select(PointEntry.user_id, func.max(PointEntry.earned_at))
                    .where(
                        PointEntry.reason == q.reason,
                        PointEntry.earned_at >= start,
                        PointEntry.earned_at < end,
                        _not_revoked(),
                        ~exists().where(
                            done.user_id == PointEntry.user_id,
                            done.reason == PointReason.quest,
                            done.ref_id == ref,
                        ),
                    )
                    .group_by(PointEntry.user_id)
                    .having(func.count() >= q.target)
                    .limit(limit)
                )
            ).all()
            for user_id, finished_at in rows:
                added += await add_entry(
                    session, user_id, q.bonus, PointReason.quest, ref, finished_at, q.title
                )
    return added


async def my_streak(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> StreakOut:
    weeks = (await weeks_of(session, [user_id]))[user_id]
    n = current_streak(weeks, now)
    nxt = next((m for m in sorted(STREAK_BONUS) if m > n), None)
    return StreakOut(
        weeks=n, this_week_done=week_index(now) in weeks, next_at=nxt,
        next_bonus=STREAK_BONUS[nxt] if nxt else None,
    )  # fmt: skip


async def my_quests(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> list[QuestOut]:
    start, end = window("month", now)
    counts = dict(
        (
            await session.execute(
                select(PointEntry.reason, func.count())
                .where(
                    PointEntry.user_id == user_id,
                    PointEntry.reason.in_({q.reason for q in QUESTS}),
                    PointEntry.earned_at >= start,
                    PointEntry.earned_at < end,
                    _not_revoked(),
                )
                .group_by(PointEntry.reason)
            )
        ).all()
    )
    return [
        QuestOut(
            key=q.key,
            title=q.title,
            text=q.text,
            progress=min(counts.get(q.reason, 0), q.target),
            target=q.target,
            bonus=q.bonus,
            done=counts.get(q.reason, 0) >= q.target,
        )  # fmt: skip
        for q in QUESTS
    ]


async def my_badges(session: AsyncSession, user_id: uuid.UUID) -> list[BadgeOut]:
    counts = dict(
        (
            await session.execute(
                select(PointEntry.reason, func.count())
                .where(
                    PointEntry.user_id == user_id,
                    PointEntry.reason.in_({b.reason for b in BADGES}),
                    _not_revoked(),
                )
                .group_by(PointEntry.reason)
            )
        ).all()
    )
    return [
        BadgeOut(
            key=b.key,
            title=b.title,
            text=b.text,
            target=b.target,
            progress=min(n, b.target),
            earned=n >= b.target,
        )  # fmt: skip
        for b in BADGES
        for n in [counts.get(b.reason, 0)]
    ]
