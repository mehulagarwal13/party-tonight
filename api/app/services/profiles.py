import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.errors import ApiError
from app.models.enums import ProfileStatus
from app.models.profile import Profile
from app.models.user import User
from app.schemas.profile import MeOut, ProfilePatch, PublicProfileOut
from app.services.images import clean_image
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
    await session.flush()
    return _me(user, profile)


async def public_profile(session: AsyncSession, username: str) -> PublicProfileOut:
    p = (
        await session.execute(select(Profile).where(Profile.username == username.lower()))
    ).scalar_one_or_none()
    if p is None or p.status == ProfileStatus.suspended:
        raise ApiError(404, "not_found", "Profile not found.")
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
    )
