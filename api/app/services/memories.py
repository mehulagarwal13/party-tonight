"""Photos from the night. Only people who were there (and the host) can post, for two weeks after
it ends; the host can take a photo down; everyone can see the photos of a finished party."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.errors import ApiError
from app.models.enums import PartyStatus, ProfileStatus
from app.models.memory import PartyMemory
from app.models.party import Party
from app.models.profile import Profile
from app.schemas.memories import MemoryOut
from app.services import flags
from app.services.blocks import hidden_hosts, require_clear
from app.services.images import clean_image
from app.services.profiles import photo_url
from app.services.reviews import REVIEW_WINDOW, attended

MAX_PER_PERSON = 5  # per party


async def _party(session: AsyncSession, party_id: uuid.UUID) -> Party:
    party = await session.get(Party, party_id)
    if party is None or party.status != PartyStatus.completed:
        raise ApiError(404, "not_found", "Party not found.")
    return party


async def post(
    session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID, data: bytes, caption: str
) -> MemoryOut:
    await flags.require(session, "memories", user_id)
    party = await _party(session, party_id)
    now = clock.utcnow()
    assert party.end_at is not None
    if now > party.end_at + REVIEW_WINDOW:
        raise ApiError(409, "memories_closed", "Photos from this party can no longer be added.")
    await require_clear(session, user_id, party.host_id)
    if user_id != party.host_id and not await attended(session, party_id, user_id):
        raise ApiError(403, "not_allowed", "Only people who were at this party can add photos.")
    count = await session.scalar(
        select(func.count()).where(
            PartyMemory.party_id == party_id, PartyMemory.author_id == user_id
        )
    )
    if int(count or 0) >= MAX_PER_PERSON:
        raise ApiError(409, "too_many", f"You can add up to {MAX_PER_PERSON} photos.")
    image = await clean_image(data, max_side=1600)
    key = f"memories/{party_id}/{uuid.uuid4().hex}.webp"
    await get_storage().save(key, image)
    row = PartyMemory(party_id=party_id, author_id=user_id, path=key, caption=caption.strip()[:200])
    session.add(row)
    await session.flush()
    return (await _out(session, [row], user_id, True))[0]


async def _out(
    session: AsyncSession, rows: list[PartyMemory], viewer_id: uuid.UUID | None, known: bool
) -> list[MemoryOut]:
    """`known`: the viewer was at the party (or hosted it), so may see who posted each photo."""
    authors = {
        p.user_id: p
        for p in await session.scalars(
            select(Profile).where(Profile.user_id.in_({r.author_id for r in rows}))
        )
    }
    storage = get_storage()
    out = []
    for r in rows:
        a = authors.get(r.author_id)
        if a is None or a.status != ProfileStatus.active:
            continue
        out.append(
            MemoryOut(
                id=r.id, photo_url=storage.public_url(r.path), caption=r.caption,
                author_first_name=a.full_name.split()[0] if known else "",
                author_photo_url=photo_url(a) if known else None,
                created_at=r.created_at, mine=viewer_id == r.author_id,
            )
        )  # fmt: skip
    return out


async def for_party(
    session: AsyncSession, party_id: uuid.UUID, viewer_id: uuid.UUID | None
) -> list[MemoryOut]:
    party = await _party(session, party_id)
    known = viewer_id is not None and (
        viewer_id == party.host_id or await attended(session, party_id, viewer_id)
    )  # who was there is for the people who were there, like the guest list
    q = select(PartyMemory).where(PartyMemory.party_id == party_id, PartyMemory.hidden.is_(False))
    if viewer_id is not None:  # not photos from someone I blocked or who blocked me
        q = q.where(PartyMemory.author_id.not_in(hidden_hosts(viewer_id)))
    rows = await session.scalars(q.order_by(PartyMemory.created_at.desc()).limit(60))
    return await _out(session, list(rows), viewer_id, known)


async def remove(
    session: AsyncSession, user_id: uuid.UUID, is_admin: bool, memory_id: uuid.UUID
) -> None:
    """The person who posted it, the party's host, or an admin can take a photo down."""
    row = await session.get(PartyMemory, memory_id)
    if row is None:
        raise ApiError(404, "not_found", "Photo not found.")
    party = await session.get(Party, row.party_id)
    if not (is_admin or row.author_id == user_id or (party and party.host_id == user_id)):
        raise ApiError(404, "not_found", "Photo not found.")
    await get_storage().delete(row.path)
    await session.delete(row)
