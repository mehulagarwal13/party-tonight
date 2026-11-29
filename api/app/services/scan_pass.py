import hashlib
import secrets
import uuid
from datetime import timedelta

from fastapi import Header
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import DbSession
from app.core.errors import ApiError
from app.models.enums import PartyStatus
from app.models.party import Party
from app.models.scan_pass import ScanPass
from app.schemas.scan_pass import ScanPassCreated, ScanPassOut
from app.services.guest_list import owned_party

MAX_ACTIVE = 5
GRACE = timedelta(hours=2)  # a pass works until this long after the party ends


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _out(p: ScanPass, now) -> ScanPassOut:  # type: ignore[no-untyped-def]
    return ScanPassOut(
        id=p.id, label=p.label, expires_at=p.expires_at, last_used_at=p.last_used_at,
        uses=p.uses, revoked=p.revoked_at is not None or p.expires_at <= now,
    )  # fmt: skip


async def create(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, label: str
) -> ScanPassCreated:
    party = await owned_party(session, host_id, party_id)
    now = clock.utcnow()
    if party.status != PartyStatus.live or party.end_at is None or party.end_at <= now:
        raise ApiError(409, "party_not_live", "Door links are for a live party that has not ended.")
    active = await session.scalar(
        select(func.count()).where(
            ScanPass.party_id == party_id, ScanPass.revoked_at.is_(None), ScanPass.expires_at > now
        )
    )
    if (active or 0) >= MAX_ACTIVE:
        raise ApiError(
            409, "too_many_passes", f"At most {MAX_ACTIVE} door links at once. Revoke one first."
        )
    raw = secrets.token_urlsafe(32)
    row = ScanPass(
        party_id=party_id, created_by=host_id, label=label.strip(), token_hash=_hash(raw),
        expires_at=party.end_at + GRACE,
    )  # fmt: skip
    session.add(row)
    await session.flush()
    return ScanPassCreated(**_out(row, now).model_dump(), token=raw)


async def list_for_party(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID
) -> list[ScanPassOut]:
    await owned_party(session, host_id, party_id)
    now = clock.utcnow()
    rows = (
        await session.scalars(
            select(ScanPass)
            .where(ScanPass.party_id == party_id)
            .order_by(ScanPass.created_at.desc())
        )
    ).all()
    return [_out(r, now) for r in rows]


async def revoke(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, pass_id: uuid.UUID
) -> None:
    await owned_party(session, host_id, party_id)
    row = await session.get(ScanPass, pass_id)
    if row is None or row.party_id != party_id:
        raise ApiError(404, "not_found", "Door link not found.")
    if row.revoked_at is None:
        row.revoked_at = clock.utcnow()


async def door_pass(
    session: DbSession, x_door_pass: str = Header(default="", max_length=100)
) -> tuple[ScanPass, Party]:
    """The door's own sign-in: the secret from the link, checked on every request. One answer for
    unknown, revoked, expired and wrong-party, so nothing is learned by guessing."""
    bad = ApiError(
        401, "invalid_pass", "This door link is not valid any more. Ask the host for a new one."
    )
    if not x_door_pass:
        raise bad
    row = await session.scalar(select(ScanPass).where(ScanPass.token_hash == _hash(x_door_pass)))
    now = clock.utcnow()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise bad
    party = await session.get(Party, row.party_id)
    if party is None:
        raise bad
    row.last_used_at, row.uses = now, row.uses + 1
    return row, party
