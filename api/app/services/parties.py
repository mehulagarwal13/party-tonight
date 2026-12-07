import re
import secrets
import unicodedata
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.errors import ApiError
from app.models.booking import ACTIVE_STATUSES, Booking, Waitlist
from app.models.consent import ConsentKind
from app.models.enums import BookingStatus, NotificationKind, PartyStatus
from app.models.party import Party, PartyPhoto, PartyPrivate, TicketTier
from app.models.profile import Profile
from app.schemas.party import (
    AdminPartyRow,
    PartyCreate,
    PartyOut,
    PartyPatch,
    PartySummary,
    PhotoOut,
    SubmitOut,
    TierIn,
    TierOut,
    TierPatch,
)
from app.services.audit import write_audit
from app.services.consent import require_consents
from app.services.host_trust import is_new_host, trusted_hosts
from app.services.images import clean_image
from app.services.notifications import send_notification
from app.services.party_rules import (
    FIRST_TIME_CAP,
    LEAD_TIME_HOURS,
    LOCKED_AFTER_SALES,
    late_night_warning,
    locked_changes,
    min_age_for,
)

EDITABLE = {PartyStatus.draft, PartyStatus.rejected}
TRANSITIONS: dict[PartyStatus, set[PartyStatus]] = {
    PartyStatus.draft: {PartyStatus.in_review, PartyStatus.live},
    PartyStatus.in_review: {PartyStatus.live, PartyStatus.rejected, PartyStatus.cancelled},
    PartyStatus.rejected: {PartyStatus.in_review},  # our team said no: it goes back to us
    PartyStatus.live: {PartyStatus.cancelled, PartyStatus.completed, PartyStatus.in_review},
    PartyStatus.cancelled: set(),
    PartyStatus.completed: set(),
}
MAX_PHOTOS = 8
MAX_TIERS = 5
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


LIVE_EDITABLE = EDITABLE | {PartyStatus.live}


def _ensure_editable(party: Party, *, allow_live: bool = False) -> None:
    if party.status not in (LIVE_EDITABLE if allow_live else EDITABLE):
        raise ApiError(409, "not_editable", "This listing can no longer be edited.")


async def has_sales(session: AsyncSession, party_id: uuid.UUID) -> bool:
    """True once any guest has booked, asked to join or is paying."""
    q = select(func.count()).where(
        Booking.party_id == party_id, Booking.status.in_(ACTIVE_STATUSES)
    )
    return bool((await session.execute(q)).scalar_one())


async def _tiers_with_bookings(session: AsyncSession, party_id: uuid.UUID) -> set[uuid.UUID]:
    q = (
        select(Booking.tier_id)
        .where(Booking.party_id == party_id, Booking.status.in_(ACTIVE_STATUSES))
        .distinct()
    )
    return set((await session.scalars(q)).all())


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
    booked = await _tiers_with_bookings(session, party.id)
    locked = sorted(LOCKED_AFTER_SALES) if party.status == PartyStatus.live and booked else []
    base = {c: getattr(party, c) for c in PartyOut.model_fields if hasattr(party, c)}
    base.pop("locked_fields", None)
    base.pop("declarations_accepted", None)
    return PartyOut(
        **base,
        full_address=private.full_address if private else "",
        address_notes=private.address_notes if private else "",
        photos=[PhotoOut(id=p.id, url=storage.public_url(p.path)) for p in photos],
        tiers=[
            TierOut.model_validate(t, from_attributes=True).model_copy(
                update={"has_bookings": t.id in booked}
            )
            for t in tiers
        ],
        locked_fields=locked,
        declarations_accepted=party.declarations_accepted_at is not None,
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


MAX_STRIKES = 3


async def ensure_can_host(session: AsyncSession, host_id: uuid.UUID) -> None:
    """Three host cancellations pause hosting: no new drafts and no submissions."""
    profile = await session.get(Profile, host_id)
    if profile is not None and profile.strikes >= MAX_STRIKES:
        raise ApiError(
            403, "host_blocked", "Hosting is paused after three cancelled parties. Contact support."
        )


async def create_draft(session: AsyncSession, host_id: uuid.UUID, data: PartyCreate) -> PartyOut:
    await ensure_can_host(session, host_id)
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


_COPIED = (
    "title", "type", "description", "vibe_tags", "venue_type", "capacity", "min_age",
    "alcohol_policy", "food", "dress_code", "rules", "booking_mode", "gender_mode",
    "cancellation_policy", "area_label", "lat", "lng", "playlist_url",
)  # fmt: skip
MAX_DRAFTS = 10  # unfinished drafts one host may keep


async def duplicate(
    session: AsyncSession,
    host_id: uuid.UUID,
    party_id: uuid.UUID,
    *,
    start_at: datetime | None = None,  # a repeat: same length, shifted early-bird deadlines
    series_id: uuid.UUID | None = None,
) -> PartyOut:
    """ "Host again": a new draft with the same details, tickets, address and photos but no dates
    (the host picks those), no sales and no history. Photos are copied, not shared, so editing or
    deleting one party's pictures never touches the other's."""
    await ensure_can_host(session, host_id)
    source = await _owned(session, host_id, party_id)
    drafts = await session.scalar(
        select(func.count()).where(Party.host_id == host_id, Party.status == PartyStatus.draft)
    )
    if (drafts or 0) >= MAX_DRAFTS:
        raise ApiError(
            409,
            "too_many_drafts",
            f"You have {MAX_DRAFTS} unfinished drafts. Finish or delete one first.",
        )
    party = Party(host_id=host_id, **{f: getattr(source, f) for f in _COPIED})
    shift = None
    if start_at is not None and source.start_at is not None and source.end_at is not None:
        shift = start_at - source.start_at
        party.start_at, party.end_at = start_at, source.end_at + shift
        party.series_id = series_id
    session.add(party)
    await session.flush()
    private = await session.get(PartyPrivate, source.id)
    if private is not None:
        session.add(
            PartyPrivate(
                party_id=party.id,
                full_address=private.full_address,
                address_notes=private.address_notes,
            )
        )
    for tier in (
        await session.scalars(
            select(TicketTier).where(TicketTier.party_id == source.id).order_by(TicketTier.position)
        )
    ).all():
        session.add(
            TicketTier(
                party_id=party.id,
                name=tier.name,
                price_paise=tier.price_paise,
                quantity=tier.quantity,
                position=tier.position,
                sale_ends_at=tier.sale_ends_at + shift if shift and tier.sale_ends_at else None,
            )  # fmt: skip
        )
    storage = get_storage()
    photos = (
        await session.scalars(
            select(PartyPhoto).where(PartyPhoto.party_id == source.id).order_by(PartyPhoto.position)
        )
    ).all()
    for photo in photos:
        key = f"parties/{party.id}/{uuid.uuid4().hex}.webp"
        try:
            await storage.save(key, await storage.read(photo.path))
        except FileNotFoundError:  # a picture already lost from disk is simply not carried over
            continue
        session.add(PartyPhoto(party_id=party.id, path=key, position=photo.position))
    await session.flush()
    return await to_out(session, party)


STEPS = {
    "weekly": timedelta(days=7),
    "every_two_weeks": timedelta(days=14),
    "every_four_weeks": timedelta(days=28),
}


async def repeat(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, every: str, count: int
) -> list[PartyOut]:
    """Make the next dates of a regular party: draft copies on the same weekday and time, linked
    as a series. Each one is still reviewed and submitted on its own, so a repeat is no shortcut."""
    source = await _owned(session, host_id, party_id)
    if source.start_at is None or source.end_at is None:
        raise ApiError(409, "no_dates", "Set this party's date first.")
    if every not in STEPS or not 1 <= count <= 8:
        raise ApiError(422, "validation_error", "Pick how often and 1 to 8 dates.", {})
    series = source.series_id or uuid.uuid4()
    when, floor = source.start_at, clock.utcnow() + timedelta(hours=24)
    out: list[PartyOut] = []
    existing = set(
        (
            await session.scalars(
                select(Party.start_at).where(
                    Party.series_id == series, Party.status != PartyStatus.cancelled
                )
            )
        ).all()
    )
    while len(out) < count:
        when = when + STEPS[every]
        if when <= floor or when in existing:
            continue
        out.append(await duplicate(session, host_id, party_id, start_at=when, series_id=series))
    source.series_id = series
    await session.flush()
    return out


async def update_draft(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, patch: PartyPatch
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party, allow_live=True)
    data = patch.model_dump(exclude_unset=True)
    private = {k: data.pop(k) or "" for k in _PRIVATE if k in data}
    changes = {k: v for k, v in data.items() if v is not None or k in _NULLABLE} | private
    row = await session.get(PartyPrivate, party.id)
    if party.status == PartyStatus.live:
        current = {f: getattr(party, f) for f in changes if hasattr(party, f)}
        current |= {f: getattr(row, f) if row else "" for f in _PRIVATE}
        locked = locked_changes(current, changes, has_sales=await has_sales(session, party.id))
        if locked:
            raise ApiError(
                409,
                "field_locked",
                "These cannot change after guests have booked.",
                {f: "Locked after guests have booked" for f in locked},
            )
    for field, value in changes.items():
        if field not in _PRIVATE:
            setattr(party, field, value)
    if private:
        if row is None:
            session.add(PartyPrivate(party_id=party.id, **private))
        else:
            for field, value in private.items():
                setattr(row, field, value)
    await _check_times_and_capacity(session, party)
    await session.flush()
    if party.status == PartyStatus.live:  # a live listing must stay valid after every edit
        await _require_valid(session, party, for_submit=False)
        await _reopen_review_if_new_host(session, party)
    return await to_out(session, party)


async def _has_confirmed_sales(session: AsyncSession, party_id: uuid.UUID) -> bool:
    """Seats really bought. A request or an unpaid hold does not count: a puppet booking must not
    lock a new host's listing against re-review."""
    q = select(func.count()).where(
        Booking.party_id == party_id,
        Booking.status.in_([BookingStatus.confirmed, BookingStatus.checked_in]),
    )
    return bool((await session.execute(q)).scalar_one())


async def _reopen_review_if_new_host(session: AsyncSession, party: Party) -> None:
    """A new host's approved listing cannot be rewritten without a second look: if it is changed
    while nobody has booked, it goes back to review. (Once guests have booked, the fields that
    define the party are locked anyway.)"""
    if (
        party.status == PartyStatus.live
        and await is_new_host(session, party.host_id)
        and not await _has_confirmed_sales(session, party.id)
    ):
        set_status(party, PartyStatus.in_review)
        await session.flush()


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
    _ensure_editable(party, allow_live=True)  # more seats can always be added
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
    _ensure_editable(party, allow_live=True)
    tier = await _tier(session, party_id, tier_id)
    changes = {
        k: v
        for k, v in patch.model_dump(exclude_unset=True).items()
        if v is not None or k == "sale_ends_at"
    }
    if tier_id in await _tiers_with_bookings(session, party_id):
        if "price_paise" in changes and changes["price_paise"] != tier.price_paise:
            msg = "The price cannot change after guests have booked this ticket"
            raise ApiError(409, "field_locked", msg, {"price_paise": msg})
        if changes.get("quantity", tier.quantity) < tier.sold + tier.held:
            msg = "There are already more bookings than that"
            raise ApiError(422, "validation_error", msg, {"quantity": msg})
    for field, value in changes.items():
        setattr(tier, field, value)
    await session.flush()
    await _check_times_and_capacity(session, party)
    return await to_out(session, party)


async def delete_tier(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, tier_id: uuid.UUID
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party, allow_live=True)
    tier = await _tier(session, party_id, tier_id)
    if party.status == PartyStatus.live:
        if tier_id in await _tiers_with_bookings(session, party_id):
            msg = "Guests have booked this ticket"
            raise ApiError(409, "field_locked", msg, {"tiers": msg})
        remaining = (
            await session.execute(select(func.count()).where(TicketTier.party_id == party_id))
        ).scalar_one()
        if remaining <= 1:
            raise ApiError(
                422,
                "last_tier",
                "A live party needs at least one ticket type.",
                {"tiers": "Keep one ticket type"},
            )
    used = await session.scalar(select(Booking.id).where(Booking.tier_id == tier_id).limit(1))
    if used is None:
        used = await session.scalar(select(Waitlist.id).where(Waitlist.tier_id == tier_id).limit(1))
    if used is not None:  # an old hold or a waitlist place still points at it
        msg = "People have held or queued for this ticket. Set its quantity instead."
        raise ApiError(409, "field_locked", msg, {"tiers": msg})
    await session.delete(tier)
    await session.flush()
    return await to_out(session, party)


# ---- photos ----


async def add_photo(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, data: bytes
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party, allow_live=True)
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
    await _reopen_review_if_new_host(session, party)
    return await to_out(session, party)


async def delete_photo(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, photo_id: uuid.UUID
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party, allow_live=True)
    photo = await session.get(PartyPhoto, photo_id)
    if photo is None or photo.party_id != party_id:
        raise ApiError(404, "not_found", "Photo not found.")
    if party.status == PartyStatus.live:
        count = (
            await session.execute(select(func.count()).where(PartyPhoto.party_id == party_id))
        ).scalar_one()
        if count <= 1:
            raise ApiError(
                422,
                "last_photo",
                "A live party needs at least one photo.",
                {"photos": "Keep one photo"},
            )
    await get_storage().delete(photo.path)
    await session.delete(photo)
    await session.flush()
    await _reopen_review_if_new_host(session, party)
    return await to_out(session, party)


async def reorder_photos(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, photo_ids: list[uuid.UUID]
) -> PartyOut:
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party, allow_live=True)
    rows = {
        p.id: p
        for p in (
            await session.scalars(select(PartyPhoto).where(PartyPhoto.party_id == party_id))
        ).all()
    }
    if set(photo_ids) != set(rows) or len(photo_ids) != len(rows):
        raise ApiError(
            422,
            "validation_error",
            "Send every photo exactly once.",
            {"photo_ids": "Send every photo once"},
        )
    for position, pid in enumerate(photo_ids):
        rows[pid].position = position
    await session.flush()
    return await to_out(session, party)


# ---- submit and review ----


async def is_first_time_host(session: AsyncSession, host_id: uuid.UUID) -> bool:
    """A host who has not yet earned trust (see host_trust). Kept under its old name."""
    return await is_new_host(session, host_id)


async def _ensure_pipeline_room(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID
) -> None:
    """A new host has one party in review or on sale at a time, so a scammer cannot flood the
    marketplace before the first party has proved itself."""
    q = select(func.count()).where(
        Party.host_id == host_id,
        Party.id != party_id,
        Party.status.in_([PartyStatus.live, PartyStatus.in_review]),
    )
    if (await session.execute(q)).scalar_one():
        raise ApiError(
            409,
            "new_host_limit",
            "Finish your current party before listing another. This limit lifts after you have "
            "hosted two parties with guests.",
        )


def validate_listing(
    party: Party,
    private: PartyPrivate | None,
    photos: int,
    tiers: list[TicketTier],
    *,
    first_time: bool,
    now: datetime,
    for_submit: bool,
    declarations: bool = False,
) -> dict[str, str]:
    """Field name -> message. Empty means the listing is valid.

    `for_submit` adds the checks that only matter when going for review: the start must be at least
    two hours away and the legal declarations must be ticked. A live listing is re-checked after
    every edit without those two.
    """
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
    if not 100 <= len((party.description or "").strip()) <= 1000:
        errors["description"] = "Describe your party in 100 to 1000 characters"
    if not 1 <= len(party.vibe_tags or []) <= 5:
        errors["vibe_tags"] = "Choose 1 to 5 vibes"
    if photos == 0:
        errors["photos"] = "Add at least one photo"
    if not tiers:
        errors["tiers"] = "Add at least one ticket type"
    if party.start_at:
        if for_submit and party.start_at < now + timedelta(hours=LEAD_TIME_HOURS):
            errors["start_at"] = f"The party must start at least {LEAD_TIME_HOURS} hours from now"
        elif not for_submit and party.start_at <= now:
            errors["start_at"] = "The start time must be in the future"
    needed_age = min_age_for(party.alcohol_policy)
    if party.min_age < needed_age:
        errors["min_age"] = f"The minimum age must be at least {needed_age} for this alcohol policy"
    if party.capacity and first_time and party.capacity > FIRST_TIME_CAP:
        errors["capacity"] = f"First-time hosts can host up to {FIRST_TIME_CAP} guests"
    if party.capacity and sum(t.quantity for t in tiers) > party.capacity:
        errors["tiers"] = "Ticket quantities add up to more than the capacity"
    if for_submit and not declarations:
        errors["declarations"] = "Accept the host declarations to continue"
    return errors


async def _listing_inputs(session: AsyncSession, party: Party):  # type: ignore[no-untyped-def]
    private = await session.get(PartyPrivate, party.id)
    photos = (
        await session.execute(select(func.count()).where(PartyPhoto.party_id == party.id))
    ).scalar_one()
    tiers = list(
        (await session.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).all()
    )
    return private, photos, tiers


async def _require_valid(
    session: AsyncSession, party: Party, *, for_submit: bool, declarations: bool = False
) -> None:
    private, photos, tiers = await _listing_inputs(session, party)
    errors = validate_listing(
        party, private, photos, tiers,
        first_time=await is_first_time_host(session, party.host_id),
        now=clock.utcnow(), for_submit=for_submit, declarations=declarations,
    )  # fmt: skip
    if errors:
        raise ApiError(422, "incomplete_listing", "Fix the highlighted fields.", errors)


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


async def submit(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, *, declarations: bool
) -> SubmitOut:
    await ensure_can_host(session, host_id)
    party = await _owned(session, host_id, party_id)
    _ensure_editable(party)
    first_time = await is_first_time_host(session, host_id)
    if first_time:
        await _ensure_pipeline_room(session, host_id, party.id)
    await _require_valid(session, party, for_submit=True, declarations=declarations)
    await require_consents(
        session, host_id,
        [(ConsentKind.terms, None), (ConsentKind.host_agreement, None),
         (ConsentKind.host_party_declaration, party.id)],
    )  # fmt: skip
    now = clock.utcnow()
    if party.slug is None:
        await _assign_slug(session, party)
    party.rejection_reason = None
    party.declarations_accepted_at = now
    if first_time or party.status == PartyStatus.rejected:
        set_status(party, PartyStatus.in_review)
    else:
        set_status(party, PartyStatus.live)
        party.published_at = now
    await session.flush()
    warning = late_night_warning(party.end_at)
    return SubmitOut(party=await to_out(session, party), warnings=[warning] if warning else [])


async def review_queue(session: AsyncSession) -> list[AdminPartyRow]:
    rows = (
        await session.execute(
            select(Party, Profile)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(Party.status == PartyStatus.in_review)
            .order_by(Party.updated_at)
            .limit(200)
        )
    ).all()
    trusted = await trusted_hosts(session, list({p.host_id for p, _ in rows}))
    return [
        AdminPartyRow(
            id=p.id,
            title=p.title,
            status=p.status,
            host_username=profile.username,
            start_at=p.start_at,
            submitted_at=p.updated_at,
            host_new=p.host_id not in trusted,
            host_strikes=profile.strikes,
            was_live_before=p.published_at is not None,
        )  # fmt: skip
        for p, profile in rows
    ]


async def decide(
    session: AsyncSession,
    admin_id: uuid.UUID,
    party_id: uuid.UUID,
    *,
    approve: bool,
    reason: str | None = None,
) -> PartyOut:
    party = await session.get(Party, party_id)
    if party is None:
        raise ApiError(404, "not_found", "Listing not found.")
    if approve:
        set_status(party, PartyStatus.live)
        party.published_at = clock.utcnow()
        party.rejection_reason = None
    else:
        has_guests = await session.scalar(
            select(func.count()).where(
                Booking.party_id == party.id,
                # guests who cancelled for a part-refund count too: they get the rest back
                Booking.status.in_((*ACTIVE_STATUSES, BookingStatus.cancelled_by_guest)),
            )
        )
        if has_guests:  # pulled after guests had booked: refund them all, do not strand their money
            from app.services.host_cancel import cancel_all_bookings

            await cancel_all_bookings(session, party, reason or "This listing was not approved.")
        else:
            set_status(party, PartyStatus.rejected)
            party.rejection_reason = reason
    await session.flush()
    await write_audit(
        session,
        admin_id,
        "party.approve" if approve else "party.reject",
        "party",
        party.id,
        {"reason": reason},
    )
    await send_notification(
        session, party.host_id,
        NotificationKind.listing_approved if approve else NotificationKind.listing_rejected,
        {"title": party.title, "reason": reason or ""},
    )  # fmt: skip
    return await to_out(session, party)
