"""Writing point entries, and the calendar the boards and goals run on."""

import uuid
from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.points import PointEntry, PointReason, PointsAccount

IST = timezone(timedelta(hours=5, minutes=30))  # weeks and months turn over at midnight in India


def window(period: str, now: datetime) -> tuple[datetime | None, datetime | None]:
    """[start, end) of the calendar week (Monday) or month containing now, in India's time."""
    if period == "all":
        return None, None
    local = now.astimezone(IST)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        start = midnight - timedelta(days=local.weekday())
        end = start + timedelta(days=7)
    else:
        start = midnight.replace(day=1)
        end = (
            start.replace(year=start.year + 1, month=1)
            if start.month == 12
            else start.replace(month=start.month + 1)
        )
    return start.astimezone(UTC), end.astimezone(UTC)


async def ensure_account(session: AsyncSession, user_id: uuid.UUID) -> None:
    if await session.scalar(select(PointsAccount.user_id).where(PointsAccount.user_id == user_id)):
        return
    try:
        async with session.begin_nested():
            session.add(PointsAccount(user_id=user_id, balance=0, lifetime=0, hidden=False))
            await session.flush()
    except IntegrityError:
        pass  # another transaction made it a moment ago


async def add_entry(
    session: AsyncSession,
    user_id: uuid.UUID,
    points: int,
    reason: PointReason,
    ref_id: uuid.UUID,
    earned_at: datetime,
    note: str = "",
) -> bool:
    """Add one entry and move the cached totals in the same transaction. False if this fact has
    already been paid (the unique key refused it): that is how the job stays idempotent."""
    await ensure_account(session, user_id)
    try:
        async with session.begin_nested():
            session.add(
                PointEntry(
                    user_id=user_id, points=points, reason=reason, ref_id=ref_id,
                    earned_at=earned_at, note=note,
                )
            )  # fmt: skip
            await session.flush()
    except IntegrityError:
        return False
    await session.execute(
        update(PointsAccount)
        .where(PointsAccount.user_id == user_id)
        .values(balance=PointsAccount.balance + points, lifetime=PointsAccount.lifetime + points)
    )
    return True
