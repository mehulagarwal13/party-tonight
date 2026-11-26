import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, ReportStatus, ReviewRole
from app.models.party import Party
from app.models.profile import Profile
from app.models.review import Report, Review
from app.schemas.reviews import ReportIn, ReportOut, ReviewableGuest, ReviewIn, ReviewOut
from app.services.profiles import photo_url

REVIEW_WINDOW = timedelta(days=14)  # reviews open when the party ends and close two weeks later
URGENT_AFTER_END = timedelta(hours=2)  # a report this soon after the party is treated as urgent
ATTENDED = (BookingStatus.checked_in, BookingStatus.completed)


async def _profile_by_username(session: AsyncSession, username: str) -> Profile:
    p = (
        await session.scalars(select(Profile).where(Profile.username == username.strip().lower()))
    ).one_or_none()
    if p is None:
        raise ApiError(404, "not_found", "Person not found.")
    return p


async def _attended(session: AsyncSession, party_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    """Came to the party: checked in at the door (a no-show has no check-in time)."""
    q = select(func.count()).where(
        Booking.party_id == party_id,
        Booking.guest_id == user_id,
        Booking.status.in_(ATTENDED),
        Booking.checked_in_at.is_not(None),
    )
    return bool((await session.execute(q)).scalar_one())


async def create_review(session: AsyncSession, author_id: uuid.UUID, data: ReviewIn) -> ReviewOut:
    party = await session.get(Party, data.party_id)
    if party is None or party.status not in (PartyStatus.live, PartyStatus.completed):
        raise ApiError(404, "not_found", "Party not found.")
    subject = await _profile_by_username(session, data.subject)
    if subject.user_id == author_id:
        raise ApiError(
            422, "validation_error", "You cannot review yourself.", {"subject": "Not yourself"}
        )
    now = clock.utcnow()
    if party.end_at is None or now < party.end_at:
        raise ApiError(409, "too_early", "Reviews open when the party ends.")
    if now > party.end_at + REVIEW_WINDOW:
        raise ApiError(409, "review_window_closed", "The time for reviews has passed.")

    if author_id == party.host_id:  # host rates a guest who actually came
        role = ReviewRole.host_to_guest
        allowed = await _attended(session, party.id, subject.user_id)
    else:  # a guest rates the host, but only if they came
        role = ReviewRole.guest_to_host
        allowed = subject.user_id == party.host_id and await _attended(session, party.id, author_id)
    if not allowed:
        raise ApiError(
            403, "not_allowed", "Only people who were at this party can review each other."
        )

    review = Review(
        party_id=party.id, author_id=author_id, subject_id=subject.user_id,
        role=role, stars=data.stars, text=data.text.strip(),
    )  # fmt: skip
    session.add(review)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ApiError(
            409, "already_reviewed", "You have already reviewed this person for this party."
        ) from exc
    # Recomputed from the reviews themselves, so the average can never drift.
    avg, count = (
        await session.execute(
            select(func.avg(Review.stars), func.count()).where(Review.subject_id == subject.user_id)
        )
    ).one()
    subject.rating_avg, subject.rating_count = round(float(avg), 2), int(count)
    await session.flush()
    return ReviewOut(
        id=review.id, stars=review.stars,
        subject_rating_avg=subject.rating_avg, subject_rating_count=subject.rating_count,
    )  # fmt: skip


async def reviewable_guests(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID
) -> list[ReviewableGuest]:
    """Guests who checked in and whom the host has not rated yet."""
    party = await session.get(Party, party_id)
    if party is None or party.host_id != host_id:
        raise ApiError(404, "not_found", "Party not found.")
    already = select(Review.subject_id).where(
        Review.party_id == party_id, Review.author_id == host_id
    )
    rows = await session.scalars(
        select(Profile)
        .join(Booking, Booking.guest_id == Profile.user_id)
        .where(
            Booking.party_id == party_id,
            Booking.status.in_(ATTENDED),
            Booking.checked_in_at.is_not(None),
            Profile.user_id.not_in(already),
        )
        .order_by(Profile.full_name)
    )
    return [
        ReviewableGuest(
            username=p.username, first_name=p.full_name.split()[0], photo_url=photo_url(p)
        )
        for p in rows.all()
    ]


async def create_report(session: AsyncSession, reporter_id: uuid.UUID, data: ReportIn) -> ReportOut:
    if data.party_id is None and data.subject is None:
        raise ApiError(
            422, "validation_error", "Say which party or person.", {"party_id": "Required"}
        )
    subject_id = None
    if data.subject is not None:
        subject_id = (await _profile_by_username(session, data.subject)).user_id
        if subject_id == reporter_id:
            raise ApiError(
                422, "validation_error", "You cannot report yourself.", {"subject": "Not yourself"}
            )
    urgent = False
    if data.party_id is not None:
        party = await session.get(Party, data.party_id)
        if party is None or party.status not in (
            PartyStatus.live,
            PartyStatus.completed,
            PartyStatus.cancelled,
        ):
            raise ApiError(404, "not_found", "Party not found.")
        now = clock.utcnow()
        if party.start_at and party.end_at:  # during the party, or just after it
            urgent = party.start_at <= now <= party.end_at + URGENT_AFTER_END
    report = Report(
        reporter_id=reporter_id, party_id=data.party_id, subject_id=subject_id,
        category=data.category, details=data.details.strip(), urgent=urgent,
    )  # fmt: skip
    session.add(report)
    await session.flush()
    return ReportOut(id=report.id, urgent=report.urgent, status=report.status)


async def has_open_report(session: AsyncSession, party_id: uuid.UUID) -> bool:
    """For the payout job: an open report keeps the party's money on hold."""
    q = select(func.count()).where(Report.party_id == party_id, Report.status == ReportStatus.open)
    return bool((await session.execute(q)).scalar_one())
