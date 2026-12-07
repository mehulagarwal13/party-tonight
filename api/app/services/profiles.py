import secrets
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.adapters.whatsapp import whatsapp_enabled
from app.core import clock
from app.core.errors import ApiError
from app.core.security import hash_password, verify_password
from app.models.booking import Booking, Waitlist
from app.models.cohost import CoHost
from app.models.email import EmailOutbox
from app.models.enums import (
    BookingStatus,
    EmailStatus,
    PartyStatus,
    PayoutStatus,
    ProfileStatus,
    ReportStatus,
    VerificationStatus,
    WaitlistStatus,
)
from app.models.follow import Follow
from app.models.host_account import HostAccount
from app.models.memory import PartyMemory
from app.models.party import Party
from app.models.payout import Payout
from app.models.points import PointsAccount
from app.models.profile import Profile
from app.models.push import PushOutbox, PushSubscription
from app.models.review import Report, Review
from app.models.support import SupportMessage, SupportTicket
from app.models.user import RefreshToken, User
from app.models.verification import Verification
from app.models.whatsapp import WhatsAppOutbox
from app.schemas.points import LevelOut
from app.schemas.profile import MeOut, ProfilePatch, PublicProfileOut
from app.services import verification as verification_service
from app.services.audit import write_audit
from app.services.images import clean_image
from app.services.levels import level_info
from app.services.point_goals import my_badges
from app.services.verification import age_years


def age_range(age: int) -> str:
    return "18-21" if age <= 21 else "22-25" if age <= 25 else "26-30" if age <= 30 else "31+"


def photo_url(profile: Profile) -> str | None:
    if not profile.photo_path:
        return None
    # ?v= busts the browser cache when the photo is replaced under the same key
    return f"{get_storage().public_url(profile.photo_path)}?v={int(profile.updated_at.timestamp())}"


def _me(user: User, p: Profile) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        role=user.role,
        username=p.username,
        full_name=p.full_name,
        dob=p.dob,
        gender=p.gender,  # type: ignore[arg-type]
        bio=p.bio,
        interests=p.interests,
        city=p.city,
        photo_url=photo_url(p),
        is_host=p.is_host,
        verification_status=p.verification_status,
        phone_verified=user.phone_verified_at is not None,
        email_verified=user.email_verified_at is not None,
        email_notifications=user.email_notifications,
        whatsapp_alerts=user.whatsapp_alerts,
        whatsapp_available=whatsapp_enabled(),
        share_going=p.share_going,
        rating_avg=p.rating_avg,
        rating_count=p.rating_count,
        strikes=p.strikes,
    )


async def _load(session: AsyncSession, user_id: uuid.UUID) -> tuple[User, Profile]:
    row = (
        await session.execute(
            select(User, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one()
    return row[0], row[1]


async def get_me(session: AsyncSession, user_id: uuid.UUID) -> MeOut:
    return _me(*await _load(session, user_id))


async def update_me(session: AsyncSession, user_id: uuid.UUID, patch: ProfilePatch) -> MeOut:
    user, profile = await _load(session, user_id)
    for field, value in patch.model_dump(exclude_unset=True).items():
        if value is not None or field in ("gender", "city"):  # these two may be cleared
            setattr(profile, field, value)
    await session.flush()
    return _me(user, profile)


async def set_photo(session: AsyncSession, user_id: uuid.UUID, data: bytes) -> MeOut:
    image = await clean_image(data, max_side=512)
    user, profile = await _load(session, user_id)
    key = f"avatars/{uuid.uuid4().hex}.webp"  # never the user id: photo links are public
    await get_storage().save(key, image)
    if profile.photo_path and profile.photo_path != key:
        await get_storage().delete(profile.photo_path)
    profile.photo_path = key
    profile.updated_at = clock.utcnow()  # changes the ?v= cache buster
    # Verified means the live face matched this picture: a new picture needs a new check. (A check
    # waiting for our team is judged against the picture on screen then, so it stays.)
    if profile.verification_status == VerificationStatus.verified:
        profile.verification_status = VerificationStatus.none
    await session.flush()
    return _me(user, profile)


async def public_profile(session: AsyncSession, username: str) -> PublicProfileOut:
    p = (
        await session.execute(select(Profile).where(Profile.username == username.lower()))
    ).scalar_one_or_none()
    if p is None or p.status != ProfileStatus.active:
        raise ApiError(404, "not_found", "Profile not found.")
    level = await public_level(session, p.user_id)
    badges = await my_badges(session, p.user_id) if level else []
    return PublicProfileOut(
        username=p.username,
        first_name=p.full_name.split()[0],
        photo_url=photo_url(p),
        age_range=age_range(age_years(p.dob, clock.utcnow().date())),
        bio=p.bio,
        interests=p.interests,
        city=p.city,
        is_host=p.is_host,
        rating_avg=p.rating_avg,
        rating_count=p.rating_count,
        verified=p.verification_status == VerificationStatus.verified,
        followers=await follower_count(session, p.user_id),
        level=level,
        badges=[b.title for b in badges if b.earned],
        superhost=p.superhost_since is not None,
    )


async def public_level(session: AsyncSession, user_id: uuid.UUID) -> LevelOut | None:
    row = (
        await session.execute(
            select(PointsAccount.lifetime, PointsAccount.hidden).where(
                PointsAccount.user_id == user_id
            )
        )
    ).one_or_none()
    return None if row and row.hidden else level_info(row.lifetime if row else 0)[0]


async def follower_count(session: AsyncSession, user_id: uuid.UUID) -> int:
    return int(await session.scalar(select(func.count()).where(Follow.host_id == user_id)) or 0)


# ---- deleting an account ----

_MONEY_SETTLES_AFTER = timedelta(days=8)  # a payout is decided within a week of the party


async def delete_account(session: AsyncSession, user_id: uuid.UUID, password: str) -> None:
    """Erase the person: their name, email, phone, photo, ID fingerprint and payout account go,
    sign-in stops working, and what is left (bookings, payments, ratings) belongs to no one.

    Refused while something is still in flight, so nobody is left without a ticket or without
    their money, and refused for suspended people (deleting is not a way to shake off a ban)."""
    row = (
        await session.execute(
            select(User, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one_or_none()
    assert row is not None
    user, profile = row
    if not await verify_password(password, user.password_hash):
        raise ApiError(403, "wrong_password", "That password is not right.")
    if profile.status == ProfileStatus.suspended:
        raise ApiError(403, "suspended", "Contact support to close a suspended account.")
    complaints = await session.scalar(
        select(func.count())
        .select_from(Report)
        .outerjoin(Party, Party.id == Report.party_id)
        .where(
            Report.status.in_([ReportStatus.open, ReportStatus.resolved]),
            (Report.subject_id == user_id) | (Party.host_id == user_id),
        )
    )
    if profile.strikes > 0 or complaints:
        # Closing the account must not wipe a record of harm or a pending complaint.
        raise ApiError(
            409,
            "cannot_delete_yet",
            "Contact support to close this account: it has a record to settle.",
        )
    now = clock.utcnow()
    live_bookings = await session.scalar(
        select(func.count())
        .select_from(Booking)
        .join(Party, Party.id == Booking.party_id)
        .where(
            Booking.guest_id == user_id,
            Booking.status.in_(
                [
                    BookingStatus.requested,
                    BookingStatus.pending_payment,
                    BookingStatus.confirmed,
                    BookingStatus.checked_in,
                ]
            ),
            (Party.end_at.is_(None)) | (Party.end_at > now),
        )
    )
    if live_bookings:
        raise ApiError(409, "has_active_bookings", "Cancel your upcoming bookings first.")
    open_parties = await session.scalar(
        select(func.count()).where(
            Party.host_id == user_id,
            (
                Party.status.in_([PartyStatus.live, PartyStatus.in_review])
                & ((Party.end_at.is_(None)) | (Party.end_at > now))
            )
            | (
                (Party.status == PartyStatus.completed)
                & (Party.end_at > now - _MONEY_SETTLES_AFTER)
            ),
        )
    )
    unpaid = await session.scalar(
        select(func.count()).where(
            Payout.host_id == user_id, Payout.status != PayoutStatus.paid, Payout.amount_paise > 0
        )
    )
    if open_parties or unpaid:
        raise ApiError(
            409, "has_active_parties", "Finish or cancel your parties and wait for payouts first."
        )

    for key in (profile.photo_path,):
        if key:
            await get_storage().delete(key)
    for memory in (
        await session.scalars(select(PartyMemory).where(PartyMemory.author_id == user_id))
    ).all():  # photos they posted from parties go with them
        await get_storage().delete(memory.path)
        await session.delete(memory)
    await session.execute(
        delete(Follow).where((Follow.follower_id == user_id) | (Follow.host_id == user_id))
    )
    profile.credit_paise, profile.referral_code = 0, None  # credit is not cash: it ends here
    # Free text they wrote stays linked to the erased account, so it goes too.
    await session.execute(
        update(Booking).where(Booking.guest_id == user_id).values(request_note=None, companions=[])
    )
    await session.execute(update(Review).where(Review.author_id == user_id).values(text=""))
    tickets = (
        await session.scalars(select(SupportTicket.id).where(SupportTicket.user_id == user_id))
    ).all()
    if tickets:
        await session.execute(delete(SupportMessage).where(SupportMessage.ticket_id.in_(tickets)))
        await session.execute(delete(SupportTicket).where(SupportTicket.id.in_(tickets)))
    await session.execute(delete(CoHost).where(CoHost.user_id == user_id))
    # Devices, queued messages and waitlist places go too: nothing is sent to a deleted account.
    await session.execute(delete(WhatsAppOutbox).where(WhatsAppOutbox.user_id == user_id))
    await session.execute(delete(PushOutbox).where(PushOutbox.user_id == user_id))
    await session.execute(
        delete(EmailOutbox).where(
            EmailOutbox.user_id == user_id, EmailOutbox.status == EmailStatus.pending
        )
    )
    await session.execute(delete(PushSubscription).where(PushSubscription.user_id == user_id))
    await session.execute(
        update(Waitlist)
        .where(Waitlist.guest_id == user_id, Waitlist.status == WaitlistStatus.waiting)
        .values(status=WaitlistStatus.expired)
    )
    user.whatsapp_alerts = user.email_notifications = False
    user.email_verified_at = None
    for v in (
        await session.scalars(select(Verification).where(Verification.user_id == user_id))
    ).all():
        await verification_service.delete_evidence(v)
        v.face_embedding = None  # and the face signature is erased
    tag = user_id.hex
    user.email = f"deleted-{tag}@deleted.invalid"
    user.phone, user.phone_verified_at = None, None
    user.password_hash = await hash_password(secrets.token_urlsafe(32))
    profile.username = f"deleted_{tag[:16]}"
    profile.full_name = "Deleted user"
    profile.photo_path, profile.gender, profile.city = None, None, None
    profile.bio, profile.interests, profile.is_host = "", [], False
    profile.status = ProfileStatus.deleted
    account = await session.get(HostAccount, user_id)
    if account is not None:
        account.payout_handle = None
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await write_audit(session, user_id, "account.delete", "user", user_id, {})
    await session.flush()
