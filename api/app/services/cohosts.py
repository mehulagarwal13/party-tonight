import uuid
from datetime import datetime, timedelta

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.cohost import CoHost
from app.models.enums import NotificationKind, PartyStatus, ProfileStatus, VerificationStatus
from app.models.party import Party
from app.models.profile import Profile
from app.models.user import User
from app.schemas.blocks import BlockedPerson
from app.services import flags
from app.services.blocks import require_clear
from app.services.notifications import send_notification
from app.services.profiles import photo_url

MAX_STAFF = 3
STAFF_AFTER_END = timedelta(days=1)


async def is_staff(session: AsyncSession, user_id: uuid.UUID, party: Party) -> bool:
    """The host, or someone the host invited who said yes: they may run the door."""
    if party.host_id == user_id:
        return True
    if party.end_at is not None and clock.utcnow() > party.end_at + STAFF_AFTER_END:
        return False  # the door team's access ends a day after the party
    return bool(
        await session.scalar(
            select(
                exists().where(
                    CoHost.party_id == party.id,
                    CoHost.user_id == user_id,
                    CoHost.accepted_at.is_not(None),
                )
            )
        )
    )


async def staff_party(session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID) -> Party:
    party = await session.get(Party, party_id)
    if party is None or not await is_staff(session, user_id, party):
        raise ApiError(404, "not_found", "Party not found.")  # someone else's looks missing
    return party


async def _owned(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> Party:
    party = await session.get(Party, party_id)
    if party is None or party.host_id != host_id:
        raise ApiError(404, "not_found", "Party not found.")
    return party


async def invite(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, username: str
) -> None:
    await flags.require(session, "co_hosts", host_id)
    party = await _owned(session, host_id, party_id)
    if party.status not in (PartyStatus.live, PartyStatus.in_review, PartyStatus.draft):
        raise ApiError(409, "party_closed", "This party is over.")
    row = (
        await session.execute(
            select(Profile, User)
            .join(User, User.id == Profile.user_id)
            .where(Profile.username == username.strip().lower())
        )
    ).one_or_none()
    nobody = ApiError(404, "not_found", "We could not invite that person.")
    if row is None or row[0].status != ProfileStatus.active or row[0].user_id == host_id:
        raise nobody
    person, account = row
    if get_settings().enforce_trust_gates and (
        person.verification_status != VerificationStatus.verified
        or account.phone_verified_at is None
    ):
        raise nobody  # the same answer as "no such person": usernames reveal nothing
    await require_clear(session, host_id, person.user_id)
    existing = (await session.scalars(select(CoHost).where(CoHost.party_id == party_id))).all()
    if len(existing) >= MAX_STAFF:
        raise ApiError(409, "too_many", f"A party can have up to {MAX_STAFF} co-hosts.")
    try:
        async with session.begin_nested():
            session.add(CoHost(party_id=party_id, user_id=person.user_id, invited_by=host_id))
    except IntegrityError:
        return  # already invited
    host = await session.get(Profile, host_id)
    await send_notification(
        session,
        person.user_id,
        NotificationKind.co_host_invited,
        {
            "name": host.full_name.split()[0] if host else "A host",
            "title": party.title,
            "party_id": str(party_id),
        },
    )


async def team(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID
) -> list[dict[str, object]]:
    await _owned(session, host_id, party_id)
    rows = (
        await session.execute(
            select(Profile, CoHost.accepted_at)
            .join(CoHost, CoHost.user_id == Profile.user_id)
            .where(CoHost.party_id == party_id)
            .order_by(CoHost.created_at)
        )
    ).all()
    return [
        {
            "username": p.username,
            "first_name": p.full_name.split()[0],
            "photo_url": photo_url(p),
            "accepted": at is not None,
        }
        for p, at in rows
    ]


async def remove(
    session: AsyncSession, actor_id: uuid.UUID, party_id: uuid.UUID, username: str
) -> None:
    """The host removes someone, or a co-host leaves (their own username)."""
    party = await session.get(Party, party_id)
    person = await session.scalar(select(Profile).where(Profile.username == username.lower()))
    if party is None or person is None or actor_id not in (party.host_id, person.user_id):
        raise ApiError(404, "not_found", "Not found.")
    row = await session.scalar(
        select(CoHost).where(CoHost.party_id == party_id, CoHost.user_id == person.user_id)
    )
    if row is not None:
        await session.delete(row)


async def answer(
    session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID, accept: bool
) -> None:
    row = await session.scalar(
        select(CoHost).where(CoHost.party_id == party_id, CoHost.user_id == user_id)
    )
    if row is None:
        raise ApiError(404, "not_found", "Invitation not found.")
    if accept:
        row.accepted_at = row.accepted_at or clock.utcnow()
    else:
        await session.delete(row)


async def mine(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Party, Profile, datetime | None]]:
    """Parties I was invited to help with: (party, host profile, accepted_at)."""
    now = clock.utcnow()
    rows = (
        await session.execute(
            select(Party, Profile, CoHost.accepted_at)
            .join(CoHost, CoHost.party_id == Party.id)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(CoHost.user_id == user_id, Party.end_at > now, Party.status == PartyStatus.live)
            .order_by(Party.start_at)
        )
    ).all()
    return [(p, h, at) for p, h, at in rows]


def card(profile: Profile) -> BlockedPerson:
    return BlockedPerson(
        username=profile.username,
        first_name=profile.full_name.split()[0],
        photo_url=photo_url(profile),
    )
