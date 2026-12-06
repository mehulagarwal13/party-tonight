"""Pay points for facts that qualify but have no entry yet (see services/points.py)."""

import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import transaction
from app.services import point_goals, points

log = logging.getLogger("points")
BATCH = 500
MAX_BATCHES = 20  # a first run over a lot of history catches up over a few minutes, not in one go


async def _drain(name: str, award: Callable[[AsyncSession, int], Awaitable[int]]) -> None:
    """Each batch is its own transaction; a failing rule is logged and the others still run."""
    try:
        for _ in range(MAX_BATCHES):
            async with transaction() as session:
                if await award(session, BATCH) == 0:
                    return
    except Exception:  # noqa: BLE001
        log.exception("points job: %s failed; will retry", name)


async def run() -> None:
    now = clock.utcnow()

    async def reviews(session: AsyncSession, limit: int) -> int:
        return await points.award_reviews(session, now, limit)

    async def streaks(session: AsyncSession, limit: int) -> int:
        return await point_goals.award_streaks(session, now, limit)

    async def quests(session: AsyncSession, limit: int) -> int:
        return await point_goals.award_quests(session, now, limit)

    await _drain("attended", points.award_attended)
    await _drain("first party", points.award_first_party)  # after attended: it reads those entries
    await _drain("hosts", points.award_hosts)
    await _drain("referrals", points.award_referrals)
    await _drain("reviews", reviews)
    # Bonuses read the entries above, so they come last. One pass each: they look at everyone
    # who went out lately, so a second batch would only repeat the first.
    for name, bonus in (("streaks", streaks), ("quests", quests)):
        try:
            async with transaction() as session:
                await bonus(session, BATCH)
        except Exception:  # noqa: BLE001
            log.exception("points job: %s failed; will retry", name)


JOBS = [(60, run)]
