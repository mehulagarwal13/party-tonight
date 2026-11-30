"""Tell followers when a host they follow has a new live party. Once per person and party."""

from datetime import datetime, timedelta

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import transaction
from app.models.block import Block
from app.models.enums import NotificationKind, PartyStatus
from app.models.follow import Follow
from app.models.notification import Notification
from app.models.party import Party
from app.models.profile import Profile
from app.services.notifications import send_notification

RECENT = timedelta(days=3)  # a party that went live longer ago is not "new"
BATCH = 500  # people per run; the rest follow on the next run


async def alert_followers(session: AsyncSession, now: datetime) -> int:
    already = exists().where(
        Notification.user_id == Follow.follower_id,
        Notification.kind == NotificationKind.followed_host_party,
        Notification.ref_id == Party.id,
    )
    blocked = exists().where(
        ((Block.blocker_id == Follow.follower_id) & (Block.blocked_id == Party.host_id))
        | ((Block.blocker_id == Party.host_id) & (Block.blocked_id == Follow.follower_id))
    )
    rows = (
        await session.execute(
            select(Follow.follower_id, Party.id, Party.title, Profile.full_name)
            .join(Party, Party.host_id == Follow.host_id)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(
                Party.status == PartyStatus.live,
                Party.published_at >= now - RECENT,
                Party.end_at > now,
                ~already,
                ~blocked,
            )
            .limit(BATCH)
        )
    ).all()
    sent = 0
    for follower_id, party_id, title, host_name in rows:
        if await send_notification(
            session, follower_id, NotificationKind.followed_host_party,
            {"name": host_name.split()[0], "title": title, "party_id": str(party_id)},
            ref_id=party_id,
        ):  # fmt: skip
            sent += 1
    return sent


async def run() -> None:
    async with transaction() as session:
        await alert_followers(session, clock.utcnow())


JOBS = [(300.0, run)]
