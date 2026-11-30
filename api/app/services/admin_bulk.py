"""Finding things, and doing the same thing to many. Each item is its own savepoint, so one that
cannot be done is reported and the rest still go through; each change keeps its audit row."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.enums import PartyStatus
from app.models.party import Party
from app.models.profile import Profile
from app.schemas.ops import BulkResult, PartyHit
from app.services import admin_ops, parties


async def search_parties(
    session: AsyncSession, q: str | None, status: PartyStatus | None, limit: int = 50
) -> list[PartyHit]:
    query = (
        select(Party, Profile.username)
        .join(Profile, Profile.user_id == Party.host_id)
        .order_by(Party.updated_at.desc())
        .limit(limit)
    )
    if q and q.strip():
        term = q.strip()
        query = query.where(
            or_(
                Party.title.icontains(term, autoescape=True),
                Party.slug.icontains(term, autoescape=True),
                Party.area_label.icontains(term, autoescape=True),
                Profile.username.icontains(term, autoescape=True),
                Profile.full_name.icontains(term, autoescape=True),
            )
        )
    if status:
        query = query.where(Party.status == status)
    return [
        PartyHit(
            id=p.id, title=p.title, status=p.status, host_username=username,
            start_at=p.start_at, area_label=p.area_label, slug=p.slug,
        )
        for p, username in (await session.execute(query)).all()
    ]  # fmt: skip


async def _each(
    session: AsyncSession,
    ids: list[uuid.UUID],
    do,  # type: ignore[no-untyped-def]
) -> BulkResult:
    done: list[uuid.UUID] = []
    failed: dict[str, str] = {}
    for item in dict.fromkeys(ids):  # in order, once each
        try:
            async with session.begin_nested():
                await do(item)
            done.append(item)
        except ApiError as e:
            failed[str(item)] = e.message
    return BulkResult(done=done, failed=failed)


async def bulk_listings(
    session: AsyncSession, admin_id: uuid.UUID, ids: list[uuid.UUID], action: str, reason: str
) -> BulkResult:
    if action == "reject" and len(reason.strip()) < 5:
        raise ApiError(
            422, "validation_error", "Say why (at least 5 letters).", {"reason": "Required"}
        )

    async def do(party_id: uuid.UUID) -> None:
        await parties.decide(
            session,
            admin_id,
            party_id,
            approve=action == "approve",
            reason=reason.strip() if action == "reject" else None,
        )

    return await _each(session, ids, do)


async def bulk_reports(
    session: AsyncSession, admin_id: uuid.UUID, ids: list[uuid.UUID], note: str
) -> BulkResult:
    async def do(report_id: uuid.UUID) -> None:
        await admin_ops.resolve_report(session, admin_id, report_id, "dismissed", note.strip())

    return await _each(session, ids, do)
