import re
import secrets
import unicodedata
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.errors import ApiError
from app.models.enums import PartyStatus
from app.models.party import Party, PartyPhoto, PartyPrivate, TicketTier
from app.models.profile import Profile
from app.schemas.party import (
    AdminPartyRow,
    PartyCreate,
    PartyOut,
    PartyPatch,
    PartySummary,
    PhotoOut,
    TierIn,
    TierOut,
    TierPatch,
)
from app.services.images import clean_image

EDITABLE = {PartyStatus.draft, PartyStatus.rejected}
TRANSITIONS: dict[PartyStatus, set[PartyStatus]] = {
    PartyStatus.draft: {PartyStatus.in_review, PartyStatus.live},
    PartyStatus.in_review: {PartyStatus.live, PartyStatus.rejected},
    PartyStatus.rejected: {PartyStatus.in_review, PartyStatus.live},
    PartyStatus.live: {PartyStatus.cancelled, PartyStatus.completed},
    PartyStatus.cancelled: set(),
    PartyStatus.completed: set(),
}
MAX_PHOTOS = 8
MAX_TIERS = 5
FIRST_TIME_CAP = 30
# Columns that cannot be null; sending null for them is treated as "not provided".
_NULLABLE = {"type", "venue_type", "start_at", "end_at", "capacity", "dress_code", "area_label"}
_NULLABLE |= {"lat", "lng", "playlist_url"}
_PRIVATE = ("full_address", "address_notes")


def slugify(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:60] or "party"


def set_status(party: Party, to: PartyStatus) -> None:
    """The single place a listing changes status; enforces the allowed transitions."""
    if to not in TRANSITIONS[party.status]:
        raise ApiError(
            409, "bad_transition", f"A {party.status.value} listing cannot become {to.value}."
        )
    party.status = to


async def _owned(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> Party:
    party = await session.get(Party, party_id)
    if party is None or party.host_id != host_id:  # someone else's listing looks like a missing one
        raise ApiError(404, "not_found", "Listing not found.")
    return party


def _ensure_editable(party: Party) -> None:
    if party.status not in EDITABLE:
        raise ApiError(409, "not_editable", "This listing can no longer be edited.")


async def to_out(session: AsyncSession, party: Party) -> PartyOut:
    private = await session.get(PartyPrivate, party.id)
    photos = (
        await session.scalars(
            select(PartyPhoto).where(PartyPhoto.party_id == party.id).order_by(PartyPhoto.position)
        )
    ).all()
    tiers = (
        await session.scalars(
            select(TicketTier).where(TicketTier.party_id == party.id).order_by(TicketTier.position)
        )
    ).all()
    storage = get_storage()
    base = {c: getattr(party, c) for c in PartyOut.model_fields if hasattr(party, c)}
    return PartyOut(
        **base,
        full_address=private.full_address if private else "",
        address_notes=private.address_notes if private else "",
        photos=[PhotoOut(id=p.id, url=storage.public_url(p.path)) for p in photos],
        tiers=[TierOut.model_validate(t, from_attributes=True) for t in tiers],
    )


async def _check_times_and_capacity(session: AsyncSession, party: Party) -> None:
    if party.start_at and party.end_at and party.end_at <= party.start_at:
        msg = "End time must be after the start time"
        raise ApiError(422, "validation_error", msg, {"end_at": msg})
    if party.capacity is not None:
        total = await _tier_total(session, party.id)
        if total > party.capacity:
            msg = "Ticket quantities add up to more than the capacity"
            raise ApiError(422, "validation_error", msg, {"capacity": msg})


async def _tier_total(session: AsyncSession, party_id: uuid.UUID) -> int:
    q = select(func.coalesce(func.sum(TicketTier.quantity), 0)).where(
        TicketTier.party_id == party_id
    )
    return int((await session.execute(q)).scalar_one())


async def create_draft(session: AsyncSession, host_id: uuid.UUID, data: PartyCreate) -> PartyOut:
    values = data.model_dump(exclude_unset=True)
    private = {k: values.pop(k) or "" for k in _PRIVATE if k in values}
    values = {k: v for k, v in values.items() if v is not None or k in _NULLABLE}
    profile = await session.get(Profile, host_id)
    assert profile is not None
    profile.is_host = True  # S7 replaces this with onboarding + verification
    party = Party(host_id=host_id, **values)
    session.add(party)
    await session.flush()
    if private:
        session.add(PartyPrivate(party_id=party.id, **private))
    await _check_times_and_capacity(session, party)
    await session.flush()
    return await to_out(session, party)


async def update_draft(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, patch: PartyPatch
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    data = patch.model_dump(exclude_unset=True)
    private = {k: data.pop(k) or "" for k in _PRIVATE if k in data}
    for field, value in data.items():
        if value is not None or field in _NULLABLE:
            setattr(party, field, value)
    if private:
        row = await session.get(PartyPrivate, party.id)
        if row is None:
            session.add(PartyPrivate(party_id=party.id, **private))
        else:
            for field, value in private.items():
                setattr(row, field, value)
    await _check_times_and_capacity(session, party)
    await session.flush()
    return await to_out(session, party)


async def delete_draft(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> None:
    party = await _owned(session, host_id, party_id)
    if party.status != PartyStatus.draft:
        raise ApiError(409, "not_editable", "Only drafts can be deleted.")
    photos = (
        await session.scalars(select(PartyPhoto).where(PartyPhoto.party_id == party_id))
    ).all()
    for p in photos:
        await get_storage().delete(p.path)
    await session.delete(party)  # tiers, photos and address go with it (ON DELETE CASCADE)
    await session.flush()


async def cover_paths(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """party id -> storage key of its first photo."""
    covers: dict[uuid.UUID, str] = {}
    q = (
        select(PartyPhoto)
        .where(PartyPhoto.party_id.in_(party_ids))
        .order_by(PartyPhoto.position.desc())
    )
    for photo in (await session.scalars(q)).all():
        covers[photo.party_id] = photo.path  # lowest position is written last, so it wins
    return covers


async def my_parties(session: AsyncSession, host_id: uuid.UUID) -> list[PartySummary]:
    parties = (
        await session.scalars(
            select(Party)
            .where(Party.host_id == host_id)
            .order_by(Party.created_at.desc())
            .limit(100)
        )
    ).all()
    ids = [p.id for p in parties]
    totals = await session.execute(
        select(TicketTier.party_id, func.sum(TicketTier.sold))
        .where(TicketTier.party_id.in_(ids))
        .group_by(TicketTier.party_id)
    )
    sold = {party_id: total for party_id, total in totals.all()}
    covers = await cover_paths(session, ids)
    storage = get_storage()
    return [
        PartySummary(
            id=p.id,
            status=p.status,
            title=p.title,
            start_at=p.start_at,
            area_label=p.area_label,
            seats_sold=int(sold.get(p.id) or 0),
            capacity=p.capacity,
            cover_url=storage.public_url(covers[p.id]) if p.id in covers else None,
        )
        for p in parties
    ]


# ---- tiers ----


async def add_tier(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, data: TierIn
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    count = (
        await session.execute(select(func.count()).where(TicketTier.party_id == party_id))
    ).scalar_one()
    if count >= MAX_TIERS:
        raise ApiError(422, "too_many_tiers", f"At most {MAX_TIERS} ticket types.")
    session.add(TicketTier(party_id=party_id, position=count, **data.model_dump()))
    await session.flush()
    await _check_times_and_capacity(session, party)
    return await to_out(session, party)


async def _tier(session: AsyncSession, party_id: uuid.UUID, tier_id: uuid.UUID) -> TicketTier:
    tier = await session.get(TicketTier, tier_id)
    if tier is None or tier.party_id != party_id:
        raise ApiError(404, "not_found", "Ticket type not found.")
    return tier


async def update_tier(
    session: AsyncSession,
    host_id: uuid.UUID,
    party_id: uuid.UUID,
    tier_id: uuid.UUID,
    patch: TierPatch,
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    tier = await _tier(session, party_id, tier_id)
    for field, value in patch.model_dump(exclude_unset=True).items():
        if value is not None or field == "sale_ends_at":
            setattr(tier, field, value)
    await session.flush()
    await _check_times_and_capacity(session, party)
    return await to_out(session, party)


async def delete_tier(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, tier_id: uuid.UUID
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    await session.delete(await _tier(session, party_id, tier_id))
    await session.flush()
    return await to_out(session, party)


# ---- photos ----


async def add_photo(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, data: bytes
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    rows = (await session.scalars(select(PartyPhoto).where(PartyPhoto.party_id == party_id))).all()
    if len(rows) >= MAX_PHOTOS:
        raise ApiError(422, "too_many_photos", f"At most {MAX_PHOTOS} photos.")
    image = await clean_image(data, max_side=1600)
    key = f"parties/{party_id}/{uuid.uuid4().hex}.webp"
    await get_storage().save(key, image)
    session.add(
        PartyPhoto(
            party_id=party_id, path=key, position=max((r.position for r in rows), default=-1) + 1
        )
    )
    await session.flush()
    return await to_out(session, party)


async def delete_photo(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, photo_id: uuid.UUID
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    photo = await session.get(PartyPhoto, photo_id)
    if photo is None or photo.party_id != party_id:
        raise ApiError(404, "not_found", "Photo not found.")
    await get_storage().delete(photo.path)
    await session.delete(photo)
    await session.flush()
    return await to_out(session, party)


# ---- submit and review ----


async def is_first_time_host(session: AsyncSession, host_id: uuid.UUID) -> bool:
    q = select(func.count()).where(
        Party.host_id == host_id, Party.status.in_([PartyStatus.live, PartyStatus.completed])
    )
    return (await session.execute(q)).scalar_one() == 0


def validate_for_submit(
    party: Party,
    private: PartyPrivate | None,
    photos: int,
    tiers: list[TicketTier],
    *,
    first_time: bool,
    now: datetime,
) -> dict[str, str]:
    """Field name -> message. Empty means the listing can be submitted."""
    errors: dict[str, str] = {}
    required = {
        "type": party.type,
        "venue_type": party.venue_type,
        "start_at": party.start_at,
        "end_at": party.end_at,
        "capacity": party.capacity,
        "area_label": (party.area_label or "").strip(),
        "full_address": (private.full_address if private else "").strip(),
    }
    errors.update({k: "Required" for k, v in required.items() if not v})
    if photos == 0:
        errors["photos"] = "Add at least one photo"
    if not tiers:
        errors["tiers"] = "Add at least one ticket type"
    if party.start_at and party.start_at <= now:
        errors["start_at"] = "The start time must be in the future"
    if party.capacity and first_time and party.capacity > FIRST_TIME_CAP:
        errors["capacity"] = f"First-time hosts can host up to {FIRST_TIME_CAP} guests"
    if party.capacity and sum(t.quantity for t in tiers) > party.capacity:
        errors["tiers"] = "Ticket quantities add up to more than the capacity"
    return errors


async def _assign_slug(session: AsyncSession, party: Party) -> None:
    for _ in range(5):
        party.slug = f"{slugify(party.title)}-{secrets.token_hex(2)}"
        try:
            async with session.begin_nested():
                await session.flush()
            return
        except IntegrityError:
            continue
    raise ApiError(500, "slug_failed", "Could not create a link for this listing.")


async def submit(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    private = await session.get(PartyPrivate, party.id)
    photos = (
        await session.execute(select(func.count()).where(PartyPhoto.party_id == party.id))
    ).scalar_one()
    tiers = list(
        (await session.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).all()
    )
    first_time = await is_first_time_host(session, host_id)
    now = clock.utcnow()
    errors = validate_for_submit(party, private, photos, tiers, first_time=first_time, now=now)
    if errors:
        raise ApiError(422, "incomplete_listing", "Fix the highlighted fields.", errors)
    if party.slug is None:
        await _assign_slug(session, party)
    party.rejection_reason = None
    if first_time:
        set_status(party, PartyStatus.in_review)
    else:
        set_status(party, PartyStatus.live)
        party.published_at = now
    await session.flush()
    return await to_out(session, party)


async def review_queue(session: AsyncSession) -> list[AdminPartyRow]:
    rows = await session.execute(
        select(Party, Profile.username)
        .join(Profile, Profile.user_id == Party.host_id)
        .where(Party.status == PartyStatus.in_review)
        .order_by(Party.updated_at)
        .limit(200)
    )
    return [
        AdminPartyRow(
            id=p.id,
            title=p.title,
            status=p.status,
            host_username=name,
            start_at=p.start_at,
            submitted_at=p.updated_at,
        )  # fmt: skip
        for p, name in rows.all()
    ]


async def decide(
    session: AsyncSession, party_id: uuid.UUID, *, approve: bool, reason: str | None = None
) -> PartyOut:
    party = await session.get(Party, party_id)
    if party is None:
        raise ApiError(404, "not_found", "Listing not found.")
    if approve:
        set_status(party, PartyStatus.live)
        party.published_at = clock.utcnow()
        party.rejection_reason = None
    else:
        set_status(party, PartyStatus.rejected)
        party.rejection_reason = reason
    await session.flush()
    return await to_out(session, party)
