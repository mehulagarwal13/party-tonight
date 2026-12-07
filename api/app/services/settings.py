"""Admin-editable settings. OWNER: platform dev (dev-a). See docs/DEV-A-PLATFORM-PLAN.md (P2).

Reads go through a short in-process cache so pricing does not hit the database for every
quote. A change shows up at once in the process that made it and within CACHE_SECONDS in any
other. A key with no row falls back to the default in core/config.py.
"""

import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.setting import Setting

CACHE_SECONDS = 30.0
MAX_BPS = 2500  # no fee or commission above 25%: a typo guard, not a business rule
MAX_TDS_BPS = 2000  # section 194-O is 0.1% to 5%; above 20% is certainly a typo
MAX_AUTO_PAYOUT_PAISE = 100_000_000  # Rs 10 lakh
PAYOUT_MODES = ("auto", "manual")
# key -> the largest value allowed (the smallest is 0)
LIMITS = {
    "guest_fee_bps": MAX_BPS,
    "host_commission_bps": MAX_BPS,
    "superhost_commission_bps": MAX_BPS,
    "tds_bps": MAX_TDS_BPS,
    "auto_payout_max_paise": MAX_AUTO_PAYOUT_PAISE,
}
KEYS = tuple(LIMITS)

_cache: dict[str, tuple[Any, float]] = {}  # key -> (value, expires at monotonic time)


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
    if not 0 <= value <= LIMITS[key]:
        unit = "paise" if key.endswith("paise") else "basis points, 100 = 1%"
        msg = f"Must be between 0 and {LIMITS[key]} ({unit})."
        raise ApiError(422, "validation_error", msg, {key: msg})
    row = await session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=str(value)))
    else:
        row.value = str(value)
    await session.flush()
    _cache.pop(key, None)


async def get_payout_mode(session: AsyncSession) -> str:
    """ "manual": an admin pays hosts by hand. "auto": the worker sends released payouts."""
    hit = _cache.get("payout_mode")
    if hit and hit[1] > time.monotonic():
        return str(hit[0])
    row = await session.get(Setting, "payout_mode")
    value = row.value if row else get_settings().payout_mode
    mode = value if value in PAYOUT_MODES else "manual"  # anything odd fails safe
    _cache["payout_mode"] = (mode, time.monotonic() + CACHE_SECONDS)
    return mode


async def set_payout_mode(session: AsyncSession, mode: str) -> None:
    if mode not in PAYOUT_MODES:
        msg = "Must be auto or manual."
        raise ApiError(422, "validation_error", msg, {"payout_mode": msg})
    row = await session.get(Setting, "payout_mode")
    if row is None:
        session.add(Setting(key="payout_mode", value=mode))
    else:
        row.value = mode
    await session.flush()
    _cache.pop("payout_mode", None)
