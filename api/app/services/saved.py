import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.enums import PartyStatus, ProfileStatus
from app.models.party import Party
from app.models.profile import Profile
from app.models.saved import SavedParty
from app.schemas.discover import FeedPage
from app.services import discover

MAX_SAVED = 200


async def save(session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID) -> None:
    """Bookmark a live party. Saving twice is fine (nothing changes)."""
    row = (
        await session.execute(
            select(Party.status, Profile.status)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(Party.id == party_id)
        )
    ).one_or_none()
    if row is None or row[0] != PartyStatus.live or row[1] != ProfileStatus.active:
        raise ApiError(404, "not_found", "Party not found.")
    if len(await ids(session, user_id)) >= MAX_SAVED:
        raise ApiError(409, "too_many_saved", f"You can save up to {MAX_SAVED} parties.")
    try:
        async with session.begin_nested():  # a double tap undoes only the second insert
            session.add(SavedParty(user_id=user_id, party_id=party_id))
    except IntegrityError:
        return


async def unsave(session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID) -> None:
    row = await session.scalar(
        select(SavedParty).where(SavedParty.user_id == user_id, SavedParty.party_id == party_id)
    )
    if row is not None:
        await session.delete(row)


async def ids(session: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        (
            await session.scalars(
                select(SavedParty.party_id)
                .where(SavedParty.user_id == user_id)
                .order_by(SavedParty.created_at.desc())
                .limit(MAX_SAVED)
            )
        ).all()
    )


async def saved_parties(session: AsyncSession, user_id: uuid.UUID) -> FeedPage:
    """The cards for what I saved: parties that ended or were cancelled drop out by themselves."""
    mine = await ids(session, user_id)
    if not mine:
        return FeedPage(items=[], next_cursor=None)
    return await discover.feed(
        session, when=None, area=None, vibe=None, max_price=None, size=None, alcohol=None,
        cursor=None, limit=50, only_ids=mine,
    )  # fmt: skip
