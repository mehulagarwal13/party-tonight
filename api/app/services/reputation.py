"""What people say about each other, and a guest's track record for the hosts deciding on them."""

import base64
import json
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, ProfileStatus, ReviewRole, VerificationStatus
from app.models.party import Party
from app.models.profile import Profile
from app.models.review import Review
from app.schemas.reputation import GuestStats, ReviewItem, ReviewsOut
from app.services.profiles import photo_url

TRACK_RECORD_WINDOW = timedelta(days=365)


def _encode(created: datetime, review_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(
        json.dumps([created.isoformat(), str(review_id)]).encode()
    ).decode()


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw_time, raw_id = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        when = datetime.fromisoformat(raw_time)
        if when.tzinfo is None:
            raise ValueError("naive time")
        return when, uuid.UUID(raw_id)
    except (ValueError, TypeError) as exc:
        raise ApiError(422, "invalid_cursor", "That page link is not valid.") from exc


async def list_reviews(
    session: AsyncSession, username: str, limit: int = 10, cursor: str | None = None
) -> ReviewsOut:
    subject = await session.scalar(select(Profile).where(Profile.username == username.lower()))
    if subject is None or subject.status != ProfileStatus.active:
        raise ApiError(404, "not_found", "Profile not found.")
    author = Profile
    query = (
        select(Review, author, Party.title)
        .join(author, author.user_id == Review.author_id)
        .join(Party, Party.id == Review.party_id)
        .where(Review.subject_id == subject.user_id, author.status == ProfileStatus.active)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        when, rid = _decode(cursor)
        query = query.where(
            (Review.created_at < when) | ((Review.created_at == when) & (Review.id < rid))
        )
    rows = (await session.execute(query)).all()
    page = rows[:limit]
    return ReviewsOut(
        items=[
            ReviewItem(
                id=r.id,
                stars=r.stars,
                text=r.text,
                created_at=r.created_at,
                role=r.role,
                author_first_name=a.full_name.split()[0],
                author_photo_url=photo_url(a),
                party_title=title if r.role == ReviewRole.guest_to_host else None,
            )  # fmt: skip
            for r, a, title in page
        ],
        next_cursor=_encode(page[-1][0].created_at, page[-1][0].id) if len(rows) > limit else None,
    )


async def guest_stats(
    session: AsyncSession, guest_ids: list[uuid.UUID]
) -> dict[uuid.UUID, GuestStats]:
    if not guest_ids:
        return {}
    since = clock.utcnow() - TRACK_RECORD_WINDOW
    attended = (Booking.status.in_([BookingStatus.checked_in, BookingStatus.completed])) & (
        Booking.checked_in_at.is_not(None)
    )
    missed = (
        (Booking.status == BookingStatus.completed)
        & Booking.checked_in_at.is_(None)
        & (Booking.amount_paise > 0)
    )
    counts = {
        gid: (int(a or 0), int(m or 0))
        for gid, a, m in (
            await session.execute(
                select(
                    Booking.guest_id,
                    func.count().filter(attended),
                    func.count().filter(missed),
                )
                .where(Booking.guest_id.in_(guest_ids), Booking.created_at >= since)
                .group_by(Booking.guest_id)
            )
        ).all()
    }
    profiles = {
        p.user_id: p
        for p in (
            await session.scalars(select(Profile).where(Profile.user_id.in_(guest_ids)))
        ).all()
    }
    out: dict[uuid.UUID, GuestStats] = {}
    for gid in guest_ids:
        p = profiles.get(gid)
        a, m = counts.get(gid, (0, 0))
        out[gid] = GuestStats(
            attended=a, missed=m,
            rating_avg=p.rating_avg if p else 0.0, rating_count=p.rating_count if p else 0,
            verified=bool(p and p.verification_status == VerificationStatus.verified),
            member_since=p.created_at.year if p and p.created_at else None,
        )  # fmt: skip
    return out
