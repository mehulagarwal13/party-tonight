"""Superhost: hosts who keep throwing parties people come to, rate well, rarely cancel and fill
the room. Checked every hour over the last twelve months (workers/superhost.py): a host who meets
every target becomes a Superhost, one who stops meeting them loses it, and both are told. Perks:
a badge, the "Superhost picks" strip on the home feed and a lower commission on new bookings
(services/pricing.py)."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.enums import (
    NotificationKind,
    PartyStatus,
    ProfileStatus,
    ReviewRole,
    VerificationStatus,
)
from app.models.party import Party, TicketTier
from app.models.profile import Profile
from app.models.review import Review
from app.schemas.host_extras import SuperhostGoal, SuperhostOut
from app.services import settings
from app.services.host_cancel import CANCEL_STRIKE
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
    cancelled = await session.scalar(  # by the host, with guests let down; not our take-downs
        select(func.count()).where(
            AuditLog.actor_id == profile.user_id,
            AuditLog.action == CANCEL_STRIKE,
            AuditLog.created_at >= since,
        )
    )
    avg, count = (  # as a host only, this year: reviews from parties they went to do not count
        await session.execute(
            select(func.avg(Review.stars), func.count()).where(
                Review.subject_id == profile.user_id,
                Review.role == ReviewRole.guest_to_host,
                Review.created_at >= since,
            )
        )
    ).one()
    rating, reviews = round(float(avg or 0), 2), int(count)
    rated = reviews >= RATINGS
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
            text=f"you are at {rating:.1f}" if rated else f"from at least {RATINGS} guest reviews",
            # until there are enough reviews, count them; after that it is met or not
            progress=int(rating >= RATING) if rated else reviews,
            target=1 if rated else RATINGS,
            done=rated and rating >= RATING,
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
    # Only hosts who could qualify are looked at closely: today's Superhosts (who may lose it) and
    # hosts with enough finished parties this year. Everyone else is skipped in one query.
    busy = (
        select(Party.host_id)
        .where(Party.status == PartyStatus.completed, Party.end_at >= now - WINDOW)
        .group_by(Party.host_id)
        .having(func.count() >= PARTIES)
    )
    hosts = (
        await session.scalars(
            select(Profile).where(Profile.superhost_since.is_not(None) | Profile.user_id.in_(busy))
        )
    ).all()
    earned = lost = 0
    for profile in hosts:
        meets = profile.status == ProfileStatus.active and all(
            g.done for g in await _facts(session, profile, now)
        )
        if meets == (profile.superhost_since is not None):
            continue
        # conditional, so two workers running at once cannot both tell the host
        changed = await session.execute(
            update(Profile)
            .where(
                Profile.user_id == profile.user_id,
                Profile.superhost_since.is_(None)
                if meets
                else Profile.superhost_since.is_not(None),
            )
            .values(superhost_since=now if meets else None)
            .execution_options(synchronize_session="fetch")
        )
        if not changed.rowcount:  # type: ignore[attr-defined]
            continue
        earned, lost = earned + meets, lost + (not meets)
        kind = NotificationKind.superhost_earned if meets else NotificationKind.superhost_lost
        await send_notification(session, profile.user_id, kind, {})
    await session.flush()
    return {"earned": earned, "lost": lost}
