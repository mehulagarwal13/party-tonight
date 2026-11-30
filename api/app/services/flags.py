"""Feature flags. A flag with no row uses its default here, so the app works with an empty table.

A person is in a rollout when a stable hash of (flag, person) falls under the percentage: the same
person always gets the same answer, and raising the percentage only ever adds people.
"""

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.feature_flag import FeatureFlag

DEFAULTS: dict[str, bool] = {
    "referrals": True,  # rewards for inviting friends
    "transfers": True,  # giving a ticket to a friend
    "memories": True,  # photos from the night
    "announcements": True,  # host updates to ticket holders
    "co_hosts": True,  # door team
}


def in_rollout(key: str, user_id: uuid.UUID | None, percent: int) -> bool:
    if percent >= 100:
        return True
    if percent <= 0 or user_id is None:
        return False
    digest = hashlib.sha256(f"{key}:{user_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 100 < percent


async def _rows(session: AsyncSession) -> dict[str, FeatureFlag]:
    return {f.key: f for f in await session.scalars(select(FeatureFlag))}


async def evaluate(session: AsyncSession, user_id: uuid.UUID | None) -> dict[str, bool]:
    rows = await _rows(session)
    out = {}
    for key, default in DEFAULTS.items():
        row = rows.get(key)
        out[key] = (
            default
            if row is None
            else row.enabled and in_rollout(key, user_id, row.rollout_percent)
        )
    return out


async def require(session: AsyncSession, key: str, user_id: uuid.UUID | None) -> None:
    if not (await evaluate(session, user_id)).get(key, False):
        raise ApiError(404, "feature_off", "This is not available right now.")


async def enabled(session: AsyncSession, key: str, user_id: uuid.UUID | None = None) -> bool:
    return (await evaluate(session, user_id)).get(key, False)


async def set_flag(
    session: AsyncSession, key: str, *, enabled: bool, rollout_percent: int, note: str
) -> FeatureFlag:
    if key not in DEFAULTS:
        raise ApiError(404, "not_found", "Unknown flag.")
    row = (await _rows(session)).get(key)
    if row is None:
        row = FeatureFlag(key=key)
        session.add(row)
    row.enabled, row.rollout_percent, row.note = enabled, rollout_percent, note[:200]
    await session.flush()
    return row


async def listing(session: AsyncSession) -> list[dict[str, object]]:
    rows = await _rows(session)
    return [
        {
            "key": k,
            "enabled": rows[k].enabled if k in rows else default,
            "rollout_percent": rows[k].rollout_percent if k in rows else 100,
            "note": rows[k].note if k in rows else "",
            "default": default,
        }
        for k, default in DEFAULTS.items()
    ]
