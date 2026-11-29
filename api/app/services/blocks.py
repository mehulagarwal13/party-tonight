import uuid

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.block import Block
from app.models.booking import Booking, Waitlist
from app.models.enums import BookingStatus, ProfileStatus, Role, WaitlistStatus
from app.models.party import Party
from app.models.profile import Profile
from app.models.user import User
from app.schemas.blocks import BlockedPerson
from app.services.profiles import photo_url


def not_available() -> ApiError:
    """The one answer for every blocked action, so nobody learns who blocked whom."""
    return ApiError(403, "not_available", "This is not available to you.")


async def between(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> bool:
    """True if either of the two has blocked the other."""
    return (
        await session.scalar(
            select(Block.id)
            .where(
                or_(
                    (Block.blocker_id == a) & (Block.blocked_id == b),
                    (Block.blocker_id == b) & (Block.blocked_id == a),
                )
            )
            .limit(1)
        )
    ) is not None


async def require_clear(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> None:
    if await between(session, a, b):
        raise not_available()


def hidden_hosts(viewer_id: uuid.UUID):  # type: ignore[no-untyped-def]
    """A query of the hosts this viewer should not see parties from (either direction)."""
    return (
        select(Block.blocked_id)
        .where(Block.blocker_id == viewer_id)
        .union(select(Block.blocker_id).where(Block.blocked_id == viewer_id))
    )


async def block_user(session: AsyncSession, blocker_id: uuid.UUID, target_id: uuid.UUID) -> None:
    if target_id == blocker_id:
        raise ApiError(422, "validation_error", "You cannot block yourself.")
    target = await session.get(User, target_id)
    if target is None or target.role == Role.admin:  # the team must always be reachable
        raise ApiError(404, "not_found", "Person not found.")
    try:
        async with session.begin_nested():
            session.add(Block(blocker_id=blocker_id, blocked_id=target_id))
    except IntegrityError:
        return  # already blocked
    # What is still only a hope ends now: waitlist places and unanswered requests between them.
    await session.execute(
        update(Waitlist)
        .where(
            Waitlist.status.in_([WaitlistStatus.waiting, WaitlistStatus.offered]),
            Waitlist.party_id.in_(
                select(Party.id).where(Party.host_id.in_([blocker_id, target_id]))
            ),
            Waitlist.guest_id.in_([blocker_id, target_id]),
        )
        .values(status=WaitlistStatus.expired)
    )
    pending = (
        await session.scalars(
            select(Booking.id)
            .join(Party, Party.id == Booking.party_id)
            .where(
                Booking.status == BookingStatus.requested,
                or_(
                    (Party.host_id == blocker_id) & (Booking.guest_id == target_id),
                    (Party.host_id == target_id) & (Booking.guest_id == blocker_id),
                ),
            )
        )
    ).all()
    if pending:
        from app.services import bookings

        for (
            booking_id
        ) in pending:  # the host's side says no; a guest withdrawing is the same to the host
            row = await session.get(Booking, booking_id)
            party = await session.get(Party, row.party_id) if row else None
            if party is not None:
                await bookings.reject_request(session, booking_id, party.host_id)


async def unblock_user(session: AsyncSession, blocker_id: uuid.UUID, target_id: uuid.UUID) -> None:
    row = await session.scalar(
        select(Block).where(Block.blocker_id == blocker_id, Block.blocked_id == target_id)
    )
    if row is not None:
        await session.delete(row)


async def my_blocks(session: AsyncSession, user_id: uuid.UUID) -> list[BlockedPerson]:
    rows = (
        await session.scalars(
            select(Profile)
            .join(Block, Block.blocked_id == Profile.user_id)
            .where(Block.blocker_id == user_id, Profile.status == ProfileStatus.active)
            .order_by(Block.created_at.desc())
        )
    ).all()
    return [
        BlockedPerson(
            username=p.username, first_name=p.full_name.split()[0], photo_url=photo_url(p)
        )
        for p in rows
    ]


async def user_id_for(session: AsyncSession, username: str) -> uuid.UUID:
    row = await session.scalar(
        select(Profile.user_id).where(
            Profile.username == username.lower(), Profile.status == ProfileStatus.active
        )
    )
    if row is None:
        raise ApiError(404, "not_found", "Person not found.")
    return row


async def guest_of_booking(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> uuid.UUID:
    """The guest of one of this host's bookings (so a host can block from their guest list)."""
    row = (
        await session.execute(
            select(Booking.guest_id, Party.host_id)
            .join(Party, Party.id == Booking.party_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None or row[1] != host_id:
        raise ApiError(404, "not_found", "Booking not found.")
    return row[0]
