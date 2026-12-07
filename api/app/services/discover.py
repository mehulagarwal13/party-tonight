import base64
import json
import math
import uuid
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import Numeric, String, and_, cast, exists, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.errors import ApiError
from app.core.timewin import IST, When, window
from app.models.enums import AlcoholPolicy, PartyStatus, ProfileStatus, VerificationStatus
from app.models.party import Party, PartyPhoto, TicketTier
from app.models.profile import Profile
from app.schemas.discover import FeedItem, FeedPage, HostCard, PartyPublic, TierPublic
from app.services.blocks import hidden_hosts
from app.services.parties import cover_paths
from app.services.profiles import photo_url
from app.services.vibes import VIBES

Size = Literal["small", "medium", "large"]
_SIZES = {"small": (None, 15), "medium": (16, 30), "large": (31, None)}  # by capacity
PriceBand = Literal["free", "to_500", "500_to_1000", "over_1000"]  # by the cheapest ticket
_PRICES: dict[str, tuple[int, int | None]] = {  # paise, inclusive
    "free": (0, 0),
    "to_500": (1, 50000),
    "500_to_1000": (50001, 100000),
    "over_1000": (100001, None),
}
PUBLIC_STATUSES = (PartyStatus.live, PartyStatus.completed, PartyStatus.cancelled)


def _host(profile: Profile) -> HostCard:
    return HostCard(
        username=profile.username,
        first_name=profile.full_name.split()[0],
        photo_url=photo_url(profile),
        rating_avg=profile.rating_avg,
        rating_count=profile.rating_count,
        verified=profile.verification_status == VerificationStatus.verified,
        member_since=profile.created_at.year if profile.created_at else None,
        superhost=profile.superhost_since is not None,
    )


def encode_cursor(start_at: datetime, party_id: uuid.UUID) -> str:
    raw = json.dumps([start_at.isoformat(), str(party_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode()


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        start, pid = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        when = datetime.fromisoformat(start)
        if when.tzinfo is None:
            raise ValueError("naive time")
        return when, uuid.UUID(pid)
    except (ValueError, TypeError) as exc:
        raise ApiError(422, "invalid_cursor", "That page link is not valid.") from exc


GRID_DECIMALS = 2  # 0.01 degree is about 1.1 km
CARD_PHOTOS = 6  # enough to swipe through on a card without making the feed heavy


async def _gallery(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    """party id -> its first few photo paths in the host's order (the cover is first)."""
    out: dict[uuid.UUID, list[str]] = {}
    if not party_ids:
        return out
    q = (
        select(PartyPhoto.party_id, PartyPhoto.path)
        .where(PartyPhoto.party_id.in_(party_ids))
        .order_by(PartyPhoto.party_id, PartyPhoto.position, PartyPhoto.id)
    )
    for party_id, path in (await session.execute(q)).all():
        paths = out.setdefault(party_id, [])
        if len(paths) < CARD_PHOTOS:
            paths.append(path)
    return out


def _km(near: tuple[float, float, int], party: Party) -> int | None:
    """Whole kilometres, rounded up: far too coarse to work out where a home is."""
    if party.lat is None or party.lng is None:
        return None
    lat, lng, _ = near
    plat, plng = (
        round(party.lat, GRID_DECIMALS),
        round(party.lng, GRID_DECIMALS),
    )  # snapped, as above
    a = (
        math.sin(math.radians(plat - lat) / 2) ** 2
        + math.cos(math.radians(lat))
        * math.cos(math.radians(plat))
        * math.sin(math.radians(plng - lng) / 2) ** 2
    )
    return max(1, math.ceil(12742 * math.asin(math.sqrt(a))))


async def feed(
    session: AsyncSession,
    *,
    when: list[When] | None,
    area: str | None,
    vibe: list[str] | None,
    max_price: int | None,
    size: list[Size] | None,
    alcohol: list[AlcoholPolicy] | None,
    cursor: str | None,
    limit: int,
    only_ids: list[uuid.UUID] | None = None,
    viewer_id: uuid.UUID | None = None,
    q_text: str | None = None,
    on: date | None = None,
    near: tuple[float, float, int] | None = None,  # latitude, longitude, radius in km
    price: list[PriceBand] | None = None,
    superhost: bool = False,
) -> FeedPage:
    """Within one filter, several choices mean "any of them"; across filters, all must hold."""
    if vibe and any(v not in VIBES for v in vibe):
        raise ApiError(422, "validation_error", "Unknown vibe.", {"vibe": "Unknown vibe"})
    now = clock.utcnow()

    # The cheapest ticket and the seats left, worked out per party by the database. These are
    # correlated subqueries (not one big grouped join) so Postgres can walk the parties already in
    # start order, stop after the page, and add up tickets only for the rows it returns: the cost
    # follows the page size, not the number of parties on the site.
    price_from = (
        select(func.min(TicketTier.price_paise))
        .where(TicketTier.party_id == Party.id)
        .correlate(Party)
        .scalar_subquery()
    )
    seats_left = (
        select(func.sum(TicketTier.quantity - TicketTier.sold - TicketTier.held))
        .where(TicketTier.party_id == Party.id)
        .correlate(Party)
        .scalar_subquery()
    )
    has_tickets = exists().where(TicketTier.party_id == Party.id)  # a party with none is not shown
    q = (
        select(Party, Profile, price_from.label("price_from"), seats_left.label("seats_left"))
        .join(Profile, Profile.user_id == Party.host_id)
        .where(
            Party.status == PartyStatus.live,
            Profile.status == ProfileStatus.active,
            Party.end_at > now,  # not over yet
            has_tickets,
        )
    )
    if viewer_id is not None:  # parties of anyone blocked either way stay out of this person's feed
        q = q.where(Party.host_id.not_in(hidden_hosts(viewer_id)))
    if superhost:  # the "Superhost picks" strip
        q = q.where(Profile.superhost_since.is_not(None))
    if only_ids is not None:  # "my saved parties": the same cards, narrowed to these
        q = q.where(Party.id.in_(only_ids))
    if when:
        spans = []
        for which in dict.fromkeys(when):
            start, end = window(which, now)
            spans.append(
                and_(Party.start_at >= start, Party.start_at < end)
                if start
                else Party.start_at < end
            )
        q = q.where(or_(*spans))
    if area:
        q = q.where(Party.area_label.icontains(area.strip(), autoescape=True))
    for term in (q_text or "").split()[:5]:  # every word must match something about the party
        q = q.where(
            or_(
                Party.title.icontains(term, autoescape=True),
                Party.description.icontains(term, autoescape=True),
                Party.area_label.icontains(term, autoescape=True),
                Party.vibe_tags.cast(String).icontains(term, autoescape=True),
                Profile.full_name.istartswith(term, autoescape=True),  # first name only
            )
        )
    if on is not None:  # a calendar day in India
        day_start = datetime(on.year, on.month, on.day, tzinfo=IST)
        q = q.where(Party.start_at >= day_start, Party.start_at < day_start + timedelta(days=1))
    if near is not None:  # a box around the person first (cheap, indexed later if needed)
        lat, lng, radius = near
        dlat = radius / 111.0
        dlng = radius / (111.0 * max(0.2, math.cos(math.radians(lat))))
        # Search runs on the pin SNAPPED to a grid of about 1 km, never the host's exact point:
        # an exact box would let repeated searches narrow in on the real spot.
        snapped_lat = func.round(cast(Party.lat, Numeric(10, 6)), GRID_DECIMALS)
        snapped_lng = func.round(cast(Party.lng, Numeric(10, 6)), GRID_DECIMALS)
        pad = 10**-GRID_DECIMALS  # a cell's width, so a party in a neighbouring cell is not lost
        q = q.where(
            snapped_lat.between(lat - dlat - pad, lat + dlat + pad),
            snapped_lng.between(lng - dlng - pad, lng + dlng + pad),
        )
    if vibe:  # tags are a fixed list, so matching the quoted JSON text is exact and portable
        q = q.where(or_(*(Party.vibe_tags.cast(String).contains(f'"{v}"') for v in set(vibe))))
    if max_price is not None:
        q = q.where(price_from <= max_price)
    if price:
        bands = []
        for band in dict.fromkeys(price):
            low, high = _PRICES[band]
            bands.append(
                and_(
                    price_from >= low,
                    price_from <= high if high is not None else true(),
                )
            )
        q = q.where(or_(*bands))
    if size:
        ranges = []
        for bucket in dict.fromkeys(size):
            few, many = _SIZES[bucket]
            ranges.append(
                and_(
                    Party.capacity >= few if few is not None else true(),
                    Party.capacity <= many if many is not None else true(),
                )
            )
        q = q.where(or_(*ranges))
    if alcohol:
        q = q.where(Party.alcohol_policy.in_(set(alcohol)))
    if cursor:  # keyset pagination: stable even when listings are added between pages
        c_start, c_id = decode_cursor(cursor)
        q = q.where(or_(Party.start_at > c_start, and_(Party.start_at == c_start, Party.id > c_id)))
    q = q.order_by(Party.start_at, Party.id).limit(limit + 1)

    rows = (await session.execute(q)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    covers = await cover_paths(session, [p.id for p, *_ in rows])
    gallery = await _gallery(session, [p.id for p, *_ in rows])
    storage = get_storage()
    items = [
        FeedItem(
            id=p.id,
            slug=p.slug or "",
            title=p.title,
            cover_url=storage.public_url(covers[p.id]) if p.id in covers else None,
            photos=[storage.public_url(path) for path in gallery.get(p.id, [])],
            area_label=p.area_label,
            start_at=p.start_at,  # type: ignore[arg-type]
            end_at=p.end_at,  # type: ignore[arg-type]
            vibe_tags=p.vibe_tags,
            price_from_paise=int(price_from),
            seats_left=max(0, int(seats_left)),
            capacity=p.capacity or 0,
            sold_out=int(seats_left) <= 0,
            min_age=p.min_age,
            alcohol_policy=p.alcohol_policy,
            host=_host(host),
            distance_km=_km(near, p) if near else None,
        )
        for p, host, price_from, seats_left in rows
    ]
    last = rows[-1][0] if rows else None
    next_cursor = encode_cursor(last.start_at, last.id) if more and last and last.start_at else None
    return FeedPage(items=items, next_cursor=next_cursor)


async def party_public(session: AsyncSession, slug: str) -> PartyPublic:
    row = (
        await session.execute(
            select(Party, Profile)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(Party.slug == slug, Party.status.in_(PUBLIC_STATUSES))
        )
    ).one_or_none()
    if row is None or row[1].status != ProfileStatus.active:
        raise ApiError(404, "not_found", "Party not found.")
    party, host = row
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
    now = clock.utcnow()
    storage = get_storage()
    seats_left = sum(max(0, t.quantity - t.sold - t.held) for t in tiers)
    return PartyPublic(
        id=party.id,
        slug=party.slug or "",
        status=party.status,
        title=party.title,
        type=party.type,
        description=party.description,
        vibe_tags=party.vibe_tags,
        venue_type=party.venue_type,
        start_at=party.start_at,  # type: ignore[arg-type]
        end_at=party.end_at,  # type: ignore[arg-type]
        capacity=party.capacity or 0,
        min_age=party.min_age,
        alcohol_policy=party.alcohol_policy,
        food=party.food,
        dress_code=party.dress_code,
        rules=party.rules,
        booking_mode=party.booking_mode,
        cancellation_policy=party.cancellation_policy,
        area_label=party.area_label,
        playlist_url=party.playlist_url,
        photos=[storage.public_url(p.path) for p in photos],
        tiers=[
            TierPublic(
                id=t.id,
                name=t.name,
                price_paise=t.price_paise,
                seats_left=max(0, t.quantity - t.sold - t.held),
                on_sale=t.sale_ends_at is None or t.sale_ends_at > now,
                sale_ends_at=t.sale_ends_at,
            )
            for t in tiers
        ],
        seats_left=seats_left,
        sold_out=seats_left == 0,
        host=_host(host),
    )
