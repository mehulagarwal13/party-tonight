"""What a guest sees about their bookings. The ticket and the address appear only once a booking is
confirmed; the address comes ONLY from access.address_for."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking, Waitlist
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    ProfileStatus,
    VerificationStatus,
    WaitlistStatus,
)
from app.models.party import Party, PartyPhoto, TicketTier
from app.models.profile import Profile
from app.models.review import Review
from app.schemas.bookings import (
    AddressOut,
    Attendee,
    AttendeesOut,
    BookingDetail,
    BookingOut,
    RefundPreviewOut,
)
from app.services import refunds, transfers
from app.services.access import address_for
from app.services.blocks import hidden_hosts
from app.services.profiles import age_range, photo_url
from app.services.reviews import REVIEW_WINDOW
from app.services.tickets import make_ticket_token
from app.services.verification import age_years

SHOWS_TICKET = (BookingStatus.confirmed, BookingStatus.checked_in)
GUEST_CAN_CANCEL = (BookingStatus.requested, BookingStatus.pending_payment, BookingStatus.confirmed)
CURRENT = (
    BookingStatus.requested,
    BookingStatus.pending_payment,
    BookingStatus.confirmed,
    BookingStatus.checked_in,
)


def _seconds_left(b: Booking, now: datetime) -> int | None:
    return max(0, int((b.hold_expires_at - now).total_seconds())) if b.hold_expires_at else None


async def _covers(session: AsyncSession, party_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    out: dict[uuid.UUID, str] = {}
    rows = await session.scalars(
        select(PartyPhoto)
        .where(PartyPhoto.party_id.in_(party_ids))
        .order_by(PartyPhoto.position.desc())
    )
    for p in rows.all():
        out[p.party_id] = p.path  # the lowest position is read last, so it wins
    return out


def _out(b: Booking, party: Party, tier_name: str, cover: str | None, now: datetime) -> BookingOut:
    return BookingOut(
        id=b.id,
        party_id=party.id,
        party_slug=party.slug or "",
        party_title=party.title,
        status=b.status,
        quantity=b.quantity,
        tier_name=tier_name,
        ticket_paise=b.amount_paise,
        fee_paise=b.fee_paise,
        total_paise=b.amount_paise + b.fee_paise,
        companions=b.companions or [],
        discount_paise=b.discount_paise,
        credit_used_paise=b.credit_used_paise,
        offer_paise=b.offer_paise,
        hold_expires_at=b.hold_expires_at,
        seconds_left=_seconds_left(b, now),
        request_note=b.request_note,
        start_at=party.start_at,
        area_label=party.area_label,
        cover_url=get_storage().public_url(cover) if cover else None,
        created_at=b.created_at,
    )


async def my_bookings(session: AsyncSession, guest_id: uuid.UUID, scope: str) -> list[BookingOut]:
    now = clock.utcnow()
    q = (
        select(Booking, Party, TicketTier.name)
        .join(Party, Party.id == Booking.party_id)
        .join(TicketTier, TicketTier.id == Booking.tier_id)
        .where(Booking.guest_id == guest_id)
    )
    upcoming = (Booking.status.in_(CURRENT)) & (Party.end_at > now)
    if scope == "upcoming":
        q = q.where(upcoming).order_by(Party.start_at, Booking.id)
    else:
        q = q.where(~upcoming).order_by(Party.start_at.desc(), Booking.id)
    rows = (await session.execute(q.limit(100))).all()
    covers = await _covers(session, [p.id for _, p, _ in rows])
    return [_out(b, p, name, covers.get(p.id), now) for b, p, name in rows]


async def booking_detail(
    session: AsyncSession, booking_id: uuid.UUID, guest_id: uuid.UUID
) -> BookingDetail:
    row = (
        await session.execute(
            select(Booking, Party, TicketTier.name, Profile)
            .join(Party, Party.id == Booking.party_id)
            .join(TicketTier, TicketTier.id == Booking.tier_id)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if (
        row is None or row[0].guest_id != guest_id
    ):  # someone else's booking looks like a missing one
        raise ApiError(404, "not_found", "Booking not found.")
    b, party, tier_name, host = row
    now = clock.utcnow()
    covers = await _covers(session, [party.id])
    base = _out(b, party, tier_name, covers.get(party.id), now)
    confirmed = b.status in SHOWS_TICKET
    address = await address_for(session, party.id, guest_id) if confirmed else None
    started = party.start_at is not None and party.start_at <= now
    can_cancel = b.status in GUEST_CAN_CANCEL and not started
    preview = None
    if can_cancel and b.status == BookingStatus.confirmed:
        p = await refunds.refund_preview(session, b.id, "guest")
        preview = RefundPreviewOut(
            ticket_refund_paise=p.ticket_refund_paise,
            fee_refund_paise=p.fee_refund_paise,
            total_paise=p.total_paise,
            percent=p.percent,
        )
    can_review = False
    if (
        b.status in (BookingStatus.checked_in, BookingStatus.completed)
        and b.checked_in_at is not None
        and party.end_at is not None
        and party.end_at <= now <= party.end_at + REVIEW_WINDOW
    ):
        rated = await session.scalar(
            select(Review.id).where(
                Review.party_id == party.id,
                Review.author_id == guest_id,
                Review.subject_id == party.host_id,
            )
        )
        can_review = rated is None
    return BookingDetail(
        **base.model_dump(),
        end_at=party.end_at,
        host_first_name=host.full_name.split()[0],
        host_username=host.username,
        can_review_host=can_review,
        ticket_token=make_ticket_token(b.id, b.ticket_version) if confirmed else None,
        address=AddressOut(full_address=address.full_address, address_notes=address.address_notes)
        if address
        else None,
        can_cancel=can_cancel,
        refund_preview=preview,
        cancellation_policy=party.cancellation_policy.value,
        can_transfer=(
            b.status == BookingStatus.confirmed
            and b.transferred_at is None
            and b.promo_code_id is None
            and b.credit_used_paise == 0
            and party.status == PartyStatus.live
            and party.start_at is not None
            and party.start_at - now >= transfers.TRANSFERS_CLOSE
        ),
        transferred=b.transferred_at is not None,
    )


async def owned_booking(
    session: AsyncSession, booking_id: uuid.UUID, guest_id: uuid.UUID
) -> Booking:
    b = await session.get(Booking, booking_id)
    if b is None or b.guest_id != guest_id:
        raise ApiError(404, "not_found", "Booking not found.")
    return b


async def waitlist_position(session: AsyncSession, entry: Waitlist) -> int:
    ahead = (
        await session.execute(
            select(func.count()).where(
                Waitlist.tier_id == entry.tier_id,
                Waitlist.status == WaitlistStatus.waiting,
                (Waitlist.created_at < entry.created_at)
                | ((Waitlist.created_at == entry.created_at) & (Waitlist.id < entry.id)),
            )
        )
    ).scalar_one()
    return int(ahead) + 1


async def attendees(
    session: AsyncSession,
    party_id: uuid.UUID,
    limit: int = 12,
    *,
    viewer_id: uuid.UUID | None = None,
) -> AttendeesOut:
    party = await session.get(Party, party_id)
    if party is None or party.status not in (PartyStatus.live, PartyStatus.completed):
        raise ApiError(404, "not_found", "Party not found.")
    if viewer_id is not None and viewer_id != party.host_id:
        # Only people going (or the host) see who else is going: a stranger cannot scrape it.
        going = await session.scalar(
            select(Booking.id).where(
                Booking.party_id == party_id,
                Booking.guest_id == viewer_id,
                Booking.status.in_(
                    [BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed]
                ),
            )
        )
        if going is None:
            raise ApiError(403, "not_allowed", "Book a ticket to see who is going.")
    rows = (
        await session.execute(
            select(Booking.quantity, Profile)
            .join(Profile, Profile.user_id == Booking.guest_id)
            .where(
                Booking.party_id == party_id,
                Booking.status.in_(
                    [BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed]
                ),
                Profile.status == ProfileStatus.active,
            )
            .order_by(Booking.created_at, Booking.id)
        )
    ).all()
    today = clock.utcnow().date()
    hidden = (
        set((await session.scalars(hidden_hosts(viewer_id))).all()) if viewer_id else set()
    )  # people blocked either way are counted but never shown
    shown = [(q, p) for q, p in rows if p.user_id not in hidden]
    return AttendeesOut(
        count=sum(q for q, _ in rows),
        people=[
            Attendee(
                first_name=p.full_name.split()[0],
                photo_url=photo_url(p),
                age_range=age_range(age_years(p.dob, today)),
                interests=p.interests,
                solo=q == 1,
                verified=p.verification_status == VerificationStatus.verified,
            )
            for q, p in shown[:limit]
        ],
    )
