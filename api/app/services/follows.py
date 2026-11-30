import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.enums import ProfileStatus
from app.models.follow import Follow
from app.models.profile import Profile
from app.schemas.blocks import BlockedPerson
from app.services.blocks import require_clear
from app.services.profiles import photo_url

MAX_FOLLOWING = 300


async def _host(session: AsyncSession, username: str) -> Profile:
    p = await session.scalar(select(Profile).where(Profile.username == username.strip().lower()))
    if p is None or p.status != ProfileStatus.active or not p.is_host:
        raise ApiError(404, "not_found", "Host not found.")
    return p


async def follow(session: AsyncSession, follower_id: uuid.UUID, username: str) -> None:
    host = await _host(session, username)
    if host.user_id == follower_id:
        raise ApiError(422, "validation_error", "You cannot follow yourself.", {})
    await require_clear(session, follower_id, host.user_id)  # a block works both ways
    if len(await following(session, follower_id)) >= MAX_FOLLOWING:
        raise ApiError(409, "too_many_follows", f"You can follow up to {MAX_FOLLOWING} hosts.")
    try:
        async with session.begin_nested():  # a double tap undoes only the second insert
            session.add(Follow(follower_id=follower_id, host_id=host.user_id))
    except IntegrityError:
        return


async def unfollow(session: AsyncSession, follower_id: uuid.UUID, username: str) -> None:
    host = await _host(session, username)
    row = await session.scalar(
        select(Follow).where(Follow.follower_id == follower_id, Follow.host_id == host.user_id)
    )
    if row is not None:
        await session.delete(row)


async def following(session: AsyncSession, user_id: uuid.UUID) -> list[BlockedPerson]:
    """Hosts this person follows (same small card as the blocked list)."""
    rows = await session.scalars(
        select(Profile)
        .join(Follow, Follow.host_id == Profile.user_id)
        .where(Follow.follower_id == user_id, Profile.status == ProfileStatus.active)
        .order_by(Profile.full_name)
    )
    return [
        BlockedPerson(
            username=p.username, first_name=p.full_name.split()[0], photo_url=photo_url(p)
        )
        for p in rows.all()
    ]
