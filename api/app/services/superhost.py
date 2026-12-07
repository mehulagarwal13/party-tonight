"""Superhost: hosts who keep throwing parties people come to, rate well, rarely cancel and fill
the room. Checked every hour over the last twelve months (workers/superhost.py): a host who meets
every target becomes a Superhost, one who stops meeting them loses it, and both are told. Perks:
a badge, the "Superhost picks" strip on the home feed and a lower commission on new bookings
(services/pricing.py)."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import NotificationKind, PartyStatus, ProfileStatus, VerificationStatus
from app.models.party import Party, TicketTier
from app.models.profile import Profile
from app.schemas.host_extras import SuperhostGoal, SuperhostOut
from app.services import settings
from app.services.host_trust import qualifying_parties
from app.services.notifications import send_notification

WINDOW = timedelta(days=365)
PARTIES = 5  # finished parties with at least 3 paying guests checked in, none reported
RATING = 4.7
RATINGS = 5  # a rating needs this many reviews behind it
MAX_CANCELLED = 1
FULL = 0.9  # a full house: this share of the tickets sold


async def _facts(session: AsyncSession, profile: Profile, now: datetime) -> list[SuperhostGoal]:
    since = now - WINDOW
    good = (await qualifying_parties(session, [profile.user_id])).get(profile.user_id, set())
    recent = (
        set(
            (
                await session.scalars(
                    select(Party.id).where(Party.id.in_(good), Party.end_at >= since)
                )
            ).all()
        )
        if good
        else set()
    )
    full = 0
    if recent:
        sold = await session.execute(
            select(func.sum(TicketTier.sold), func.sum(TicketTier.quantity))
            .where(TicketTier.party_id.in_(recent))
            .group_by(TicketTier.party_id)
        )
        full = sum(1 for s, q in sold.all() if q and s >= q * FULL)
    cancelled = await session.scalar(
        select(func.count()).where(
            Party.host_id == profile.user_id,
            Party.status == PartyStatus.cancelled,
            Party.cancelled_at >= since,
        )
    )
    rated = profile.rating_count >= RATINGS
    return [
        SuperhostGoal(
            key="parties",
            title="5 great parties",
            text="finished, with 3+ paying guests at the door",
            progress=min(len(recent), PARTIES),
            target=PARTIES,
            done=len(recent) >= PARTIES,
        ),
        SuperhostGoal(
            key="rating",
            title=f"rated {RATING}+",
            text=f"you are at {profile.rating_avg:.1f}"
            if rated
            else f"from at least {RATINGS} reviews",
            # until there are enough reviews, count them; after that it is met or not
            progress=int(profile.rating_avg >= RATING) if rated else profile.rating_count,
            target=1 if rated else RATINGS,
            done=rated and profile.rating_avg >= RATING,
        ),
        SuperhostGoal(
            key="reliable",
            title="rarely cancel",
            text=f"at most {MAX_CANCELLED} cancelled party this year",
            progress=int(cancelled or 0),
            target=MAX_CANCELLED,
            done=(cancelled or 0) <= MAX_CANCELLED,
        ),
        SuperhostGoal(
            key="full_house",
            title="a full house",
            text=f"sell {int(FULL * 100)}% of the tickets at one party",
            progress=min(full, 1),
            target=1,
            done=full >= 1,
        ),
        SuperhostGoal(
            key="verified",
            title="face verified",
            text="so guests know who is hosting",
            progress=int(profile.verification_status == VerificationStatus.verified),
            target=1,
            done=profile.verification_status == VerificationStatus.verified,
        ),
    ]


async def progress(session: AsyncSession, host_id: uuid.UUID, now: datetime) -> SuperhostOut:
    profile = await session.get(Profile, host_id)
    assert profile is not None
    return SuperhostOut(
        superhost=profile.superhost_since is not None,
        since=profile.superhost_since,
        goals=await _facts(session, profile, now),
        commission_bps=await settings.get_int(session, "host_commission_bps"),
        superhost_commission_bps=await settings.get_int(session, "superhost_commission_bps"),
    )


async def check_all(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Give or take the status from every host. Safe to run any number of times."""
    hosts = (
        await session.scalars(
            select(Profile).where(
                (Profile.is_host.is_(True)) | (Profile.superhost_since.is_not(None))
            )
        )
    ).all()
    earned = lost = 0
    for profile in hosts:
        meets = profile.status == ProfileStatus.active and all(
            g.done for g in await _facts(session, profile, now)
        )
        if meets and profile.superhost_since is None:
            profile.superhost_since = now
            earned += 1
            await send_notification(session, profile.user_id, NotificationKind.superhost_earned, {})
        elif not meets and profile.superhost_since is not None:
            profile.superhost_since = None
            lost += 1
            await send_notification(session, profile.user_id, NotificationKind.superhost_lost, {})
    await session.flush()
    return {"earned": earned, "lost": lost}
