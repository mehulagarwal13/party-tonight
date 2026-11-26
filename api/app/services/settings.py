"""Admin-editable settings. OWNER: platform dev (dev-a). See docs/DEV-A-PLATFORM-PLAN.md (P2).

Reads go through a short in-process cache so pricing does not hit the database for every
quote. A change shows up at once in the process that made it and within CACHE_SECONDS in any
other. A key with no row falls back to the default in core/config.py.
"""

import time
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.setting import Setting

CACHE_SECONDS = 30.0
MAX_BPS = 2500  # no fee or commission above 25%: a typo guard, not a business rule
KEYS = ("guest_fee_bps", "host_commission_bps")

_cache: dict[str, tuple[int, float]] = {}  # key -> (value, expires at monotonic time)


@dataclass(frozen=True)
class FeeRates:
    guest_fee_bps: int
    host_commission_bps: int


def clear_cache() -> None:
    _cache.clear()


def _default(key: str) -> int:
    return int(getattr(get_settings(), key))


async def get_int(session: AsyncSession, key: str) -> int:
    if key not in KEYS:
        raise KeyError(key)
    hit = _cache.get(key)
    if hit and hit[1] > time.monotonic():
        return hit[0]
    row = await session.get(Setting, key)
    value = int(row.value) if row else _default(key)
    _cache[key] = (value, time.monotonic() + CACHE_SECONDS)
    return value


async def get_rates(session: AsyncSession) -> FeeRates:
    return FeeRates(
        guest_fee_bps=await get_int(session, "guest_fee_bps"),
        host_commission_bps=await get_int(session, "host_commission_bps"),
    )


async def set_int(session: AsyncSession, key: str, value: int) -> None:
    if key not in KEYS:
        raise KeyError(key)
    if not 0 <= value <= MAX_BPS:
        msg = f"Must be between 0 and {MAX_BPS} (basis points, 100 = 1%)."
        raise ApiError(422, "validation_error", msg, {key: msg})
    row = await session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=str(value)))
    else:
        row.value = str(value)
    await session.flush()
    _cache.pop(key, None)
