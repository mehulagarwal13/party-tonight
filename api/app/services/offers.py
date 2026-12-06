"""Platform offers: a discount WE fund, applied automatically, time-boxed, with a budget.

Same shape as promotions: the discount comes off the ticket BEFORE the booking is stored (so fees,
refunds and payouts need no special case), and it is part of booking.platform_credit_paise, so the
host is topped up at payout and never earns less. An offer and a promo code never stack: the guest
gets whichever saves more (a tie goes to the offer); wallet credit applies afterwards.

`claim` takes budget and the per-guest use with conditional UPDATEs (never read-then-write), so
parallel bookings cannot overspend or beat the limit. `release` gives them back, and is called
from promotions.release, whose booking.released_at marker makes it run once per booking.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.offer import Offer, OfferKind, OfferScope, OfferStatus, OfferUse
from app.models.party import Party
from app.models.profile import Profile
from app.models.user import User
from app.schemas.offer import AdminOffer, OfferBody, OfferCard, OfferPatch, OfferStats, PreviewOut

CEILING_PAISE = (
    200_000  # most any offer may take off one booking (Rs 2000): a typo cannot give it away
)
MAX_DAYS = 60  # longest an offer may run
EARNED = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)
NULLABLE = {"max_discount_paise", "area", "per_user_limit", "budget_paise"}


def _changed(result: Any) -> int:
    return cast("CursorResult[Any]", result).rowcount


def rupees(paise: int) -> str:
    whole, part = divmod(paise, 100)
    return f"₹{whole:,}" if part == 0 else f"₹{whole:,}.{part:02d}"


def headline(kind: OfferKind, value: int, cap: int | None) -> str:
    if kind == OfferKind.flat:
        return f"{rupees(value)} OFF"
    return f"{value}% OFF" + (f" up to {rupees(cap)}" if cap else "")


def discount(kind: OfferKind, value: int, cap: int | None, min_ticket: int, list_paise: int) -> int:
    """Paise off a booking of `list_paise`: the offer's rule, its own cap, then the platform
    ceiling, and never more than the booking costs. Zero when the minimum is not met."""
    if list_paise <= 0 or list_paise < min_ticket:
        return 0
    off = (list_paise * value + 50) // 100 if kind == OfferKind.percent else value
    return max(0, min(off, cap or CEILING_PAISE, CEILING_PAISE, list_paise))


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def matches(offer: Offer, party: Party) -> bool:
    if offer.scope == OfferScope.parties:
        return str(party.id) in offer.party_ids
    if offer.scope == OfferScope.hosts:
        return str(party.host_id) in offer.host_ids
    if offer.scope == OfferScope.area:
        return bool(offer.area) and offer.area.lower() in (party.area_label or "").lower()  # type: ignore[union-attr]
    return True


def user_limit(offer: Offer) -> int | None:
    return 1 if offer.first_booking_only else offer.per_user_limit


def state(offer: Offer, now: datetime) -> str:
    if offer.status != OfferStatus.active:
        return offer.status.value
    if now < _utc(offer.starts_at):
        return "scheduled"
    if now >= _utc(offer.ends_at):
        return "expired"
    if offer.budget_paise is not None and offer.used_paise >= offer.budget_paise:
        return "exhausted"
    return "live"


async def live_offers(session: AsyncSession, now: datetime) -> list[Offer]:
    """Offers running right now with budget left, most important first."""
    rows = await session.scalars(
        select(Offer)
        .where(
            Offer.status == OfferStatus.active,
            Offer.starts_at <= now,
            Offer.ends_at > now,
            or_(Offer.budget_paise.is_(None), Offer.used_paise < Offer.budget_paise),
        )
        .order_by(Offer.priority.desc(), Offer.ends_at, Offer.id)
        .limit(50)
    )
    return list(rows)


@dataclass(frozen=True)
class Hit:
    offer: Offer
    paise: int


async def _first_booking(session: AsyncSession, guest_id: uuid.UUID) -> bool:
    return (
        await session.scalar(
            select(Booking.id).where(Booking.guest_id == guest_id, Booking.status.in_(EARNED))
        )
    ) is None


async def best_offer(
    session: AsyncSession, guest_id: uuid.UUID | None, party: Party, list_paise: int, now: datetime
) -> Hit | None:
    """The offer that saves this guest the most on a booking of `list_paise` (a tie goes to the
    higher priority). Pure reading. An anonymous viewer (guest_id None) is shown what a new guest
    would get, because per-guest rules cannot be checked."""
    candidates = [o for o in await live_offers(session, now) if matches(o, party)]
    used: dict[uuid.UUID, int] = {}
    first = True
    if guest_id is not None and candidates:
        used = dict(
            (
                await session.execute(
                    select(OfferUse.offer_id, OfferUse.used).where(
                        OfferUse.guest_id == guest_id,
                        OfferUse.offer_id.in_([o.id for o in candidates]),
                    )
                )
            ).all()
        )
        if any(o.first_booking_only for o in candidates):
            first = await _first_booking(session, guest_id)
    best: Hit | None = None
    for o in candidates:
        limit = user_limit(o)
        if guest_id is not None and (
            (limit is not None and used.get(o.id, 0) >= limit)
            or (o.first_booking_only and not first)
        ):
            continue
        off = discount(o.kind, o.value, o.max_discount_paise, o.min_ticket_paise, list_paise)
        if off == 0 or (o.budget_paise is not None and o.used_paise + off > o.budget_paise):
            continue
        if best is None or off > best.paise:  # candidates are already ordered by priority
            best = Hit(o, off)
    return best


async def _take_use(
    session: AsyncSession, offer_id: uuid.UUID, guest_id: uuid.UUID, limit: int
) -> None:
    gone = ApiError(409, "offer_used", "You have already used this offer.")

    async def bump() -> int:
        r = await session.execute(
            update(OfferUse)
            .where(
                OfferUse.offer_id == offer_id, OfferUse.guest_id == guest_id, OfferUse.used < limit
            )
            .values(used=OfferUse.used + 1)
        )
        return _changed(r)

    if await bump():
        return
    if (
        await session.scalar(
            select(OfferUse.used).where(
                OfferUse.offer_id == offer_id, OfferUse.guest_id == guest_id
            )
        )
        is not None
    ):
        raise gone
    try:
        async with session.begin_nested():  # a parallel first use undoes only this insert
            session.add(OfferUse(offer_id=offer_id, guest_id=guest_id, used=1))
    except IntegrityError:
        if not await bump():
            raise gone from None


async def claim(
    session: AsyncSession, offer: Offer, paise: int, guest_id: uuid.UUID, now: datetime
) -> None:
    """Take this booking's share of the budget and the guest's use, atomically. A failure raises
    and the caller's transaction (with the booking row) is rolled back."""
    won = await session.execute(
        update(Offer)
        .where(
            Offer.id == offer.id,
            Offer.status == OfferStatus.active,
            Offer.starts_at <= now,
            Offer.ends_at > now,
            or_(Offer.budget_paise.is_(None), Offer.used_paise + paise <= Offer.budget_paise),
        )
        .values(used_paise=Offer.used_paise + paise, redemptions=Offer.redemptions + 1)
    )
    if _changed(won) == 0:
        raise ApiError(
            409, "offer_changed", "That offer just ended or ran out. Check the new price."
        )
    limit = user_limit(offer)
    if limit is not None:
        await _take_use(session, offer.id, guest_id, limit)


async def release(session: AsyncSession, booking: Booking) -> None:
    """Give the budget and the guest's use back. Only promotions.release calls this, after it won
    the booking.released_at marker, so it runs once per booking."""
    if booking.offer_id is None:
        return
    await session.execute(
        update(Offer)
        .where(
            Offer.id == booking.offer_id,
            Offer.used_paise >= booking.offer_paise,
            Offer.redemptions > 0,
        )
        .values(
            used_paise=Offer.used_paise - booking.offer_paise, redemptions=Offer.redemptions - 1
        )
    )
    await session.execute(
        update(OfferUse)
        .where(
            OfferUse.offer_id == booking.offer_id,
            OfferUse.guest_id == booking.guest_id,
            OfferUse.used > 0,
        )
        .values(used=OfferUse.used - 1)
    )


# ---- what the guest-facing app sees ----


def card(offer: Offer, now: datetime, names: dict[str, str]) -> OfferCard:
    return OfferCard(
        id=offer.id, title=offer.title, subtitle=offer.subtitle,
        headline=headline(offer.kind, offer.value, offer.max_discount_paise), kind=offer.kind,
        value=offer.value, max_discount_paise=offer.max_discount_paise,
        min_ticket_paise=offer.min_ticket_paise, badge_text=offer.badge_text, flash=offer.flash,
        priority=offer.priority, starts_at=offer.starts_at, ends_at=offer.ends_at,
        seconds_left=max(0, int((_utc(offer.ends_at) - now).total_seconds())),
        scope=offer.scope, party_ids=[uuid.UUID(i) for i in offer.party_ids],
        host_ids=[uuid.UUID(i) for i in offer.host_ids],
        host_usernames=[names[i] for i in offer.host_ids if i in names], area=offer.area,
        first_booking_only=offer.first_booking_only,
    )  # fmt: skip


async def cards(session: AsyncSession, rows: list[Offer], now: datetime) -> list[OfferCard]:
    ids = [uuid.UUID(i) for o in rows for i in o.host_ids]
    names: dict[str, str] = {}
    if ids:
        found = await session.execute(
            select(Profile.user_id, Profile.username).where(Profile.user_id.in_(ids))
        )
        names = {str(u): n for u, n in found.all()}
    return [card(o, now, names) for o in rows]


def applied_message(paise: int) -> str:
    return f"Offer applied: you save {rupees(paise)}"


# ---- admin ----


def preview(
    kind: OfferKind, value: int, cap: int | None, min_ticket: int, ticket: int
) -> PreviewOut:
    off = discount(kind, value, cap, min_ticket, ticket)
    rule = (ticket * value + 50) // 100 if kind == OfferKind.percent else value
    return PreviewOut(
        headline=headline(kind, value, cap), applies=off > 0, discount_paise=off,
        price_after_paise=ticket - off, platform_ceiling_paise=CEILING_PAISE,
        capped_by_platform=off > 0 and min(rule, cap or rule) > CEILING_PAISE,
    )  # fmt: skip


def _bad(field: str, message: str) -> ApiError:
    return ApiError(422, "validation_error", message, {field: message})


async def _all_exist(
    session: AsyncSession, model: type[Party] | type[User], ids: list[uuid.UUID]
) -> bool:
    n = await session.scalar(select(func.count()).select_from(model).where(model.id.in_(ids)))
    return int(n or 0) == len(ids)


async def check(session: AsyncSession, f: dict[str, Any], now: datetime, used_paise: int) -> None:
    """The trust boundary for an offer: every rule that keeps a typo from giving tickets away."""
    f["starts_at"], f["ends_at"] = _utc(f["starts_at"]), _utc(f["ends_at"])
    if f["ends_at"] <= f["starts_at"]:
        raise _bad("ends_at", "The offer must end after it starts.")
    if f["ends_at"] - f["starts_at"] > timedelta(days=MAX_DAYS):
        raise _bad("ends_at", f"An offer can run for {MAX_DAYS} days at most.")
    if f["kind"] == OfferKind.percent and not 1 <= f["value"] <= 100:
        raise _bad("value", "Percent must be 1 to 100.")
    if f["kind"] == OfferKind.flat:
        if f["value"] > CEILING_PAISE:
            raise _bad("value", f"No offer may take more than {rupees(CEILING_PAISE)} off.")
        if f["min_ticket_paise"] and f["value"] > f["min_ticket_paise"]:
            raise _bad("value", "A flat discount cannot be more than the minimum ticket.")
    if (f["max_discount_paise"] or 0) > CEILING_PAISE:
        raise _bad("max_discount_paise", f"The cap cannot exceed {rupees(CEILING_PAISE)}.")
    if f["budget_paise"] is not None and f["budget_paise"] < max(1, used_paise):
        raise _bad("budget_paise", "The budget cannot be below what is already used.")
    scope = f["scope"]
    f["party_ids"] = list(dict.fromkeys(f["party_ids"])) if scope == OfferScope.parties else []
    f["host_ids"] = list(dict.fromkeys(f["host_ids"])) if scope == OfferScope.hosts else []
    f["area"] = (f["area"] or "").strip() or None if scope == OfferScope.area else None
    if scope == OfferScope.parties and not f["party_ids"]:
        raise _bad("party_ids", "Pick at least one party.")
    if scope == OfferScope.hosts and not f["host_ids"]:
        raise _bad("host_ids", "Pick at least one host.")
    if scope == OfferScope.area and not f["area"]:
        raise _bad("area", "Give the area text.")
    if f["party_ids"] and not await _all_exist(session, Party, f["party_ids"]):
        raise _bad("party_ids", "One of those parties does not exist.")
    if f["host_ids"] and not await _all_exist(session, User, f["host_ids"]):
        raise _bad("host_ids", "One of those hosts does not exist.")
    f["party_ids"] = [str(i) for i in f["party_ids"]]
    f["host_ids"] = [str(i) for i in f["host_ids"]]


async def _hosts_by_username(session: AsyncSession, f: dict[str, Any], *, replace: bool) -> None:
    """Admins pick hosts by @username; the offer stores their ids (input only)."""
    names = [
        n.strip().lstrip("@").lower() for n in f.pop("host_usernames", None) or [] if n.strip()
    ]
    if not names:
        return
    found = await session.execute(
        select(Profile.user_id, Profile.username).where(func.lower(Profile.username).in_(names))
    )
    rows = found.all()
    if len({r[1].lower() for r in rows}) != len(set(names)):
        raise _bad("host_usernames", "One of those usernames does not exist.")
    ids = [r[0] for r in rows]
    f["host_ids"] = ids if replace else [*f["host_ids"], *ids]


async def create(
    session: AsyncSession, admin_id: uuid.UUID, body: OfferBody, now: datetime
) -> Offer:
    f = body.model_dump()
    await _hosts_by_username(session, f, replace=False)
    await check(session, f, now, 0)
    if f["ends_at"] <= now:
        raise _bad("ends_at", "The offer must end in the future.")
    row = Offer(created_by=admin_id, **f)
    session.add(row)
    await session.flush()
    return row


async def get(session: AsyncSession, offer_id: uuid.UUID) -> Offer:
    row = await session.get(Offer, offer_id)
    if row is None:
        raise ApiError(404, "not_found", "Offer not found.")
    return row


async def update_offer(
    session: AsyncSession, offer_id: uuid.UUID, patch: OfferPatch, now: datetime
) -> Offer:
    row = await get(session, offer_id)
    if row.status == OfferStatus.ended:
        raise ApiError(409, "offer_ended", "An ended offer cannot be changed.")
    changes = {
        k: v
        for k, v in patch.model_dump(exclude_unset=True).items()
        if v is not None or k in NULLABLE
    }
    f = {k: getattr(row, k) for k in OfferBody.model_fields if k != "host_usernames"}
    f["party_ids"] = [uuid.UUID(i) for i in row.party_ids]
    f["host_ids"] = [uuid.UUID(i) for i in row.host_ids]
    f.update(changes)
    await _hosts_by_username(session, f, replace="host_ids" not in changes)
    await check(session, f, now, row.used_paise)
    if "ends_at" in changes and f["ends_at"] <= now:
        raise _bad("ends_at", "The offer must end in the future.")
    for k, v in f.items():
        setattr(row, k, v)
    await session.flush()
    return row


async def set_status(session: AsyncSession, offer_id: uuid.UUID, new: OfferStatus) -> Offer:
    """pause: active -> paused; resume: paused -> active; end: either -> ended (final)."""
    row = await get(session, offer_id)
    allowed = {
        OfferStatus.paused: (OfferStatus.active,),
        OfferStatus.active: (OfferStatus.paused,),
        OfferStatus.ended: (OfferStatus.active, OfferStatus.paused),
    }[new]
    if row.status not in allowed:
        raise ApiError(409, "bad_state", f"This offer is {row.status.value}.")
    won = await session.execute(
        update(Offer).where(Offer.id == offer_id, Offer.status == row.status).values(status=new)
    )
    if _changed(won) == 0:
        raise ApiError(409, "bad_state", "This offer was just changed. Reload and try again.")
    await session.refresh(row)
    return row


async def list_with_stats(
    session: AsyncSession, now: datetime, only: uuid.UUID | None = None
) -> list[AdminOffer]:
    q = select(Offer).order_by(Offer.created_at.desc()).limit(200)
    rows = list(await session.scalars(q.where(Offer.id == only) if only else q))
    sums = {
        oid: (n, int(saved or 0), int(gross or 0))
        for oid, n, saved, gross in (
            await session.execute(
                select(
                    Booking.offer_id,
                    func.count(),
                    func.sum(Booking.offer_paise),
                    func.sum(Booking.amount_paise + Booking.fee_paise),
                )
                .where(Booking.offer_id.in_([o.id for o in rows]), Booking.status.in_(EARNED))
                .group_by(Booking.offer_id)
            )
        ).all()
    }
    out = []
    for o, c in zip(rows, await cards(session, rows, now), strict=True):
        n, saved, gross = sums.get(o.id, (0, 0, 0))
        out.append(
            AdminOffer(
                **c.model_dump(),
                state=state(o, now),
                status=o.status,
                per_user_limit=o.per_user_limit,
                budget_paise=o.budget_paise,
                created_at=o.created_at,
                stats=OfferStats(
                    redemptions=o.redemptions,
                    used_paise=o.used_paise,
                    budget_paise=o.budget_paise,
                    bookings=n,
                    savings_paise=saved,
                    gross_paise=gross,
                ),
            )  # fmt: skip
        )
    return out
