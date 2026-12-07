"""Booking lifecycle. OWNER: guest-side dev (dev-b), S4 to S10.

Rules this module lives by:
- It is the ONLY place that changes `ticket_tiers.sold` and `ticket_tiers.held`.
- Seats move with ONE conditional statement each, never read-then-write:
    hold:  UPDATE ticket_tiers SET held = held + :n WHERE id = :id AND sold + held + :n <= quantity
  (0 rows updated means sold out). That is what makes 50 simultaneous bookings safe.
- Every status change is `UPDATE ... WHERE status = <what we saw>`: two callers never both win.
- Functions run in the caller's transaction and only flush; raising rolls everything back, including
  seats already moved, so a failure halfway never leaks a seat.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, Literal, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking, Waitlist
from app.models.consent import ConsentKind
from app.models.enums import (
    BookingMode,
    BookingStatus,
    NotificationKind,
    PartyStatus,
    PaymentStatus,
    ProfileStatus,
    RefundReason,
    WaitlistStatus,
)
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.profile import Profile
from app.services import consent, promotions
from app.services.blocks import require_clear
from app.services.notifications import send_notification
from app.services.pricing import fees_for_host, quote
from app.services.refunds import refund_booking
from app.services.transfers import clean_names
from app.services.verification import age_gate

CancelledBy = Literal["guest", "host", "admin"]
HOLD = timedelta(minutes=10)  # time to pay after booking
REQUEST_HOLD = timedelta(hours=2)  # time to pay after the host approves a request
OFFER_HOLD = timedelta(minutes=30)  # time to pay for a seat offered from the waitlist

_CANCELLABLE = {
    "guest": (BookingStatus.requested, BookingStatus.pending_payment, BookingStatus.confirmed),
    "host": (
        BookingStatus.requested,
        BookingStatus.pending_payment,
        BookingStatus.confirmed,
        BookingStatus.checked_in,
    ),
}
_CANCELLABLE["admin"] = _CANCELLABLE["host"]
_NEW_STATUS = {
    "guest": BookingStatus.cancelled_by_guest,
    "host": BookingStatus.cancelled_by_host,
    "admin": BookingStatus.cancelled_by_host,
}
_REFUND_REASON = {
    "guest": RefundReason.guest_cancel,
    "host": RefundReason.host_cancel,
    "admin": RefundReason.admin,
}


def _changed(result: Any) -> int:
    return cast("CursorResult[Any]", result).rowcount


# ---- seat counters: the only code that touches sold/held ----


async def _hold(session: AsyncSession, tier_id: uuid.UUID, n: int) -> bool:
    r = await session.execute(
        update(TicketTier)
        .where(
            TicketTier.id == tier_id, TicketTier.sold + TicketTier.held + n <= TicketTier.quantity
        )
        .values(held=TicketTier.held + n)
    )
    return _changed(r) == 1


async def _sell_now(session: AsyncSession, tier_id: uuid.UUID, n: int) -> bool:
    """Free tickets skip the payment step, so they go straight to sold."""
    r = await session.execute(
        update(TicketTier)
        .where(
            TicketTier.id == tier_id, TicketTier.sold + TicketTier.held + n <= TicketTier.quantity
        )
        .values(sold=TicketTier.sold + n)
    )
    return _changed(r) == 1


async def _release_held(session: AsyncSession, tier_id: uuid.UUID, n: int) -> None:
    await session.execute(
        update(TicketTier)
        .where(TicketTier.id == tier_id, TicketTier.held >= n)
        .values(held=TicketTier.held - n)
    )


async def _release_sold(session: AsyncSession, tier_id: uuid.UUID, n: int) -> None:
    await session.execute(
        update(TicketTier)
        .where(TicketTier.id == tier_id, TicketTier.sold >= n)
        .values(sold=TicketTier.sold - n)
    )


async def _held_to_sold(session: AsyncSession, tier_id: uuid.UUID, n: int) -> None:
    await session.execute(
        update(TicketTier)
        .where(TicketTier.id == tier_id, TicketTier.held >= n)
        .values(held=TicketTier.held - n, sold=TicketTier.sold + n)
    )


async def _seats_left(session: AsyncSession, tier_id: uuid.UUID) -> int:
    row = (
        await session.execute(
            select(TicketTier.quantity - TicketTier.sold - TicketTier.held).where(
                TicketTier.id == tier_id
            )
        )
    ).scalar_one_or_none()
    return max(0, int(row or 0))


# ---- shared helpers ----


async def _tier_and_party(session: AsyncSession, tier_id: uuid.UUID) -> tuple[TicketTier, Party]:
    row = (
        await session.execute(
            select(TicketTier, Party)
            .join(Party, Party.id == TicketTier.party_id)
            .where(TicketTier.id == tier_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Ticket not found.")
    return row[0], row[1]


def _require_bookable(party: Party, now: datetime) -> None:
    if party.status != PartyStatus.live or party.end_at is None or party.end_at <= now:
        raise ApiError(404, "not_found", "This party is not open for booking.")


async def _guest_checks(
    session: AsyncSession, guest_id: uuid.UUID, party: Party, now: datetime
) -> Profile:
    if party.host_id == guest_id:
        raise ApiError(403, "own_party", "You cannot book your own party.")
    await require_clear(session, guest_id, party.host_id)  # a block works both ways
    profile = await session.get(Profile, guest_id)
    assert profile is not None
    age_gate(profile.dob, party.min_age, now.date())
    return profile


async def _require_guest_consent(
    session: AsyncSession, guest_id: uuid.UUID, party_id: uuid.UUID
) -> None:
    await consent.require_consents(
        session, guest_id, [(ConsentKind.terms, None), (ConsentKind.guest_party_waiver, party_id)]
    )


async def _notify(
    session: AsyncSession, user_id: uuid.UUID, kind: NotificationKind, **data: object
) -> None:
    await send_notification(session, user_id, kind, dict(data))


async def _insert_booking(session: AsyncSession, booking: Booking) -> None:
    try:
        async with session.begin_nested():  # a duplicate undoes only this insert
            session.add(booking)
    except IntegrityError as exc:  # one active booking per guest per party (partial unique index)
        raise ApiError(409, "already_booked", "You already have a booking for this party.") from exc


# ---- create ----


async def create_booking(
    session: AsyncSession,
    guest_id: uuid.UUID,
    tier_id: uuid.UUID,
    quantity: int,
    note: str | None = None,
    promo_code: str | None = None,
    companions: list[str] | None = None,
) -> Booking:
    """Instant mode: hold the seats and wait for payment (10 minutes). Free tickets confirm at once.
    Request mode: record the request without holding anything; the host decides."""
    tier, party = await _tier_and_party(session, tier_id)
    now = clock.utcnow()
    _require_bookable(party, now)
    profile = await _guest_checks(session, guest_id, party, now)
    await _require_guest_consent(session, guest_id, party.id)
    if tier.sale_ends_at is not None and tier.sale_ends_at <= now:
        raise ApiError(409, "sale_ended", "Sales for this ticket have ended.")

    fees = await fees_for_host(session, party.host_id)
    price = await promotions.price_booking(
        session, guest_id, party, tier.price_paise, quantity, promo_code, now
    )
    q = quote(
        price.ticket_paise, 1,  # the discounted ticket total; fee and commission follow from it
        fee_bps=fees.guest_fee_bps, commission_bps=fees.host_commission_bps,
    )  # fmt: skip
    request_mode = party.booking_mode == BookingMode.request
    if request_mode:
        status = BookingStatus.requested
    elif q.total_charge_paise == 0:
        status = BookingStatus.confirmed
    else:
        status = BookingStatus.pending_payment
    booking = Booking(
        party_id=party.id, tier_id=tier.id, guest_id=guest_id, quantity=quantity,
        amount_paise=q.ticket_paise, fee_paise=q.fee_paise, commission_bps=fees.host_commission_bps,
        status=status, request_note=note, companions=clean_names(companions or [], quantity),
        hold_expires_at=now + HOLD if status == BookingStatus.pending_payment else None,
        discount_paise=price.discount_paise, credit_used_paise=price.credit_paise,
        platform_credit_paise=price.platform_paise,
        promo_code_id=price.promo.id if price.promo else None,
        offer_id=price.offer.id if price.offer else None, offer_paise=price.offer_paise,
    )  # fmt: skip
    await _insert_booking(session, booking)
    await promotions.claim(session, price, booking, now)

    if request_mode:
        if await _seats_left(session, tier.id) < quantity:
            raise ApiError(409, "sold_out", "Not enough seats left.")
        await _notify(
            session, party.host_id, NotificationKind.booking_request,
            name=profile.full_name.split()[0], title=party.title, party_id=str(party.id),
        )  # fmt: skip
        return booking
    taken = await (_sell_now if status == BookingStatus.confirmed else _hold)(
        session, tier.id, quantity
    )
    if not taken:
        raise ApiError(409, "sold_out", "Not enough seats left.")
    if status == BookingStatus.confirmed:
        await _notify(
            session, guest_id, NotificationKind.booking_confirmed,
            title=party.title, booking_id=str(booking.id),
        )  # fmt: skip
    await session.flush()
    return booking


# ---- confirm (called by the payment webhook) ----


async def confirm_booking(session: AsyncSession, booking_id: uuid.UUID) -> Booking:
    """pending_payment -> confirmed, held -> sold. Safe to call twice."""
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise ApiError(404, "not_found", "Booking not found.")
    if booking.status in (
        BookingStatus.confirmed,
        BookingStatus.checked_in,
        BookingStatus.completed,
    ):
        return booking
    if booking.status == BookingStatus.expired:
        raise ApiError(
            409, "booking_expired", "The hold on this booking expired before payment arrived."
        )
    if booking.status != BookingStatus.pending_payment:
        raise ApiError(409, "not_confirmable", "This booking can no longer be confirmed.")
    closed = await session.scalar(select(Party.status).where(Party.id == booking.party_id))
    if closed in (PartyStatus.cancelled, PartyStatus.completed, PartyStatus.rejected):
        raise ApiError(409, "not_confirmable", "This party is no longer taking bookings.")
    flipped = await session.execute(
        update(Booking)
        .where(Booking.id == booking_id, Booking.status == BookingStatus.pending_payment)
        .values(status=BookingStatus.confirmed, hold_expires_at=None)
    )
    if _changed(flipped) == 0:  # someone else changed it first: report what it is now
        await session.refresh(booking)
        if booking.status == BookingStatus.confirmed:
            return booking
        raise ApiError(409, "not_confirmable", "This booking can no longer be confirmed.")
    await _held_to_sold(session, booking.tier_id, booking.quantity)
    await session.execute(  # a waitlist offer that has now been paid is done
        update(Waitlist)
        .where(
            Waitlist.tier_id == booking.tier_id,
            Waitlist.guest_id == booking.guest_id,
            Waitlist.status == WaitlistStatus.offered,
        )
        .values(status=WaitlistStatus.converted)
    )
    await session.refresh(booking)
    party = await session.get(Party, booking.party_id)
    await _notify(
        session,
        booking.guest_id,
        NotificationKind.booking_confirmed,
        title=party.title if party else "",
        booking_id=str(booking.id),
    )
    return booking


# ---- request to join ----


async def _decide(
    session: AsyncSession, booking_id: uuid.UUID, host_id: uuid.UUID
) -> tuple[Booking, Party]:
    row = (
        await session.execute(
            select(Booking, Party)
            .join(Party, Party.id == Booking.party_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None or row[1].host_id != host_id:
        raise ApiError(404, "not_found", "Request not found.")
    if row[0].status != BookingStatus.requested:
        raise ApiError(409, "not_a_request", "This booking is not waiting for a decision.")
    return row[0], row[1]


async def approve_request(
    session: AsyncSession, booking_id: uuid.UUID, host_id: uuid.UUID
) -> Booking:
    """The host says yes: hold the seats and give the guest two hours to pay."""
    booking, party = await _decide(session, booking_id, host_id)
    now = clock.utcnow()
    _require_bookable(party, now)  # a request cannot be approved once the party is over or pulled
    tier = await session.get(TicketTier, booking.tier_id)
    if tier is not None and tier.sale_ends_at is not None and tier.sale_ends_at <= now:
        raise ApiError(409, "sale_ended", "Sales for this ticket have ended.")
    free = booking.amount_paise + booking.fee_paise == 0
    new = BookingStatus.confirmed if free else BookingStatus.pending_payment
    flipped = await session.execute(
        update(Booking)
        .where(Booking.id == booking_id, Booking.status == BookingStatus.requested)
        .values(status=new, decided_at=now, hold_expires_at=None if free else now + REQUEST_HOLD)
    )
    if _changed(flipped) == 0:
        raise ApiError(409, "not_a_request", "This booking is not waiting for a decision.")
    if not await (_sell_now if free else _hold)(session, booking.tier_id, booking.quantity):
        raise ApiError(409, "sold_out", "There are not enough seats left to approve this request.")
    await session.refresh(booking)
    kind = NotificationKind.booking_confirmed if free else NotificationKind.request_approved
    await _notify(session, booking.guest_id, kind, title=party.title, booking_id=str(booking.id))
    return booking


async def reject_request(
    session: AsyncSession, booking_id: uuid.UUID, host_id: uuid.UUID
) -> Booking:
    booking, party = await _decide(session, booking_id, host_id)
    flipped = await session.execute(
        update(Booking)
        .where(Booking.id == booking_id, Booking.status == BookingStatus.requested)
        .values(status=BookingStatus.rejected, decided_at=clock.utcnow())
    )
    if _changed(flipped) == 0:
        raise ApiError(409, "not_a_request", "This booking is not waiting for a decision.")
    await session.refresh(booking)
    await promotions.release(session, booking)
    await _notify(
        session, booking.guest_id, NotificationKind.request_rejected,
        title=party.title, booking_id=str(booking.id),
    )  # fmt: skip
    return booking


# ---- cancel ----


async def _has_paid(session: AsyncSession, booking_id: uuid.UUID) -> bool:
    paid = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)
    return (
        await session.scalar(
            select(Payment.id).where(Payment.booking_id == booking_id, Payment.status.in_(paid))
        )
    ) is not None


async def cancel_booking(session: AsyncSession, booking_id: uuid.UUID, by: CancelledBy) -> Booking:
    """Free the seats, refund what is owed and offer the seat to the waitlist.

    The caller has already checked that this person may cancel this booking.
    """
    row = (
        await session.execute(
            select(Booking, Party)
            .join(Party, Party.id == Booking.party_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Booking not found.")
    booking, party = row
    now = clock.utcnow()
    before = booking.status
    if before not in _CANCELLABLE[by]:
        raise ApiError(409, "not_cancellable", "This booking can no longer be cancelled.")
    if by == "guest" and party.start_at is not None and party.start_at <= now:
        raise ApiError(409, "already_started", "A party that has started cannot be cancelled.")

    flipped = await session.execute(
        update(Booking)
        .where(Booking.id == booking_id, Booking.status == before)
        .values(status=_NEW_STATUS[by], cancelled_at=now, hold_expires_at=None)
    )
    if _changed(flipped) == 0:
        raise ApiError(409, "not_cancellable", "This booking can no longer be cancelled.")
    await session.execute(  # cancelling an offered seat closes that waitlist offer
        update(Waitlist)
        .where(
            Waitlist.tier_id == booking.tier_id,
            Waitlist.guest_id == booking.guest_id,
            Waitlist.status == WaitlistStatus.offered,
        )
        .values(status=WaitlistStatus.expired)
    )
    if before == BookingStatus.pending_payment:
        await _release_held(session, booking.tier_id, booking.quantity)
    elif before in (BookingStatus.confirmed, BookingStatus.checked_in):
        await _release_sold(session, booking.tier_id, booking.quantity)
    paid = await _has_paid(session, booking_id)
    if paid:
        await refund_booking(
            session, booking_id, _REFUND_REASON[by]
        )  # a gateway refusal rolls all of this back
    if by != "guest" or not paid:  # the guest's own paid cancel keeps the code and credit used
        await promotions.release(session, booking)
    if before != BookingStatus.requested:  # a request never held a seat
        await offer_next(session, booking.tier_id)
    await session.refresh(booking)
    return booking


# ---- expiry (run by workers/holds.py) ----


async def expire_due_holds(session: AsyncSession, now: datetime) -> int:
    """Release the seats of every unpaid booking whose time is up. Safe to run twice."""
    due = (
        await session.execute(
            select(
                Booking.id, Booking.tier_id, Booking.party_id, Booking.guest_id, Booking.quantity
            )
            .where(Booking.status == BookingStatus.pending_payment, Booking.hold_expires_at <= now)
            .order_by(Booking.hold_expires_at, Booking.id)
            .limit(500)
        )
    ).all()
    expired = 0
    tiers: list[uuid.UUID] = []
    for booking_id, tier_id, _party_id, guest_id, quantity in due:
        flipped = await session.execute(
            update(Booking)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.pending_payment)
            .values(status=BookingStatus.expired)
        )
        if _changed(flipped) == 0:
            continue  # it was paid or cancelled a moment ago
        await _release_held(session, tier_id, quantity)
        expired_booking = await session.get(Booking, booking_id)
        if expired_booking is not None:
            await promotions.release(session, expired_booking)
        await session.execute(  # an unpaid waitlist offer lapses too
            update(Waitlist)
            .where(
                Waitlist.tier_id == tier_id,
                Waitlist.guest_id == guest_id,
                Waitlist.status == WaitlistStatus.offered,
            )
            .values(status=WaitlistStatus.expired)
        )
        expired += 1
        if tier_id not in tiers:
            tiers.append(tier_id)
    stale = (
        await session.scalars(
            select(Booking)
            .join(Party, Party.id == Booking.party_id)
            .where(Booking.status == BookingStatus.requested, Party.end_at <= now)
            .limit(500)
        )
    ).all()
    for request in stale:  # a request nobody answered before the party ended
        lapsed = await session.execute(
            update(Booking)
            .where(Booking.id == request.id, Booking.status == BookingStatus.requested)
            .values(status=BookingStatus.expired)
        )
        if _changed(lapsed):
            await promotions.release(session, request)
            expired += 1
    for tier_id in tiers:
        await offer_next(session, tier_id)
    return expired


# ---- waitlist ----


async def join_waitlist(
    session: AsyncSession,
    guest_id: uuid.UUID,
    party_id: uuid.UUID,
    tier_id: uuid.UUID,
    quantity: int,
) -> Waitlist:
    tier, party = await _tier_and_party(session, tier_id)
    now = clock.utcnow()
    if party.id != party_id:
        raise ApiError(404, "not_found", "Ticket not found.")
    _require_bookable(party, now)
    await _guest_checks(session, guest_id, party, now)
    await _require_guest_consent(session, guest_id, party.id)  # a free offer needs no payment step
    if await _seats_left(session, tier_id) >= quantity:
        raise ApiError(409, "seats_available", "There are seats left: book one instead.")
    active = (
        BookingStatus.requested,
        BookingStatus.pending_payment,
        BookingStatus.confirmed,
        BookingStatus.checked_in,
    )
    if await session.scalar(
        select(Booking.id).where(
            Booking.party_id == party_id, Booking.guest_id == guest_id, Booking.status.in_(active)
        )
    ):
        raise ApiError(409, "already_booked", "You already have a booking for this party.")
    entry = Waitlist(party_id=party_id, tier_id=tier_id, guest_id=guest_id, quantity=quantity)
    try:
        async with session.begin_nested():
            session.add(entry)
    except IntegrityError as exc:
        raise ApiError(
            409, "already_waiting", "You are already on the waitlist for this ticket."
        ) from exc
    return entry


async def leave_waitlist(session: AsyncSession, guest_id: uuid.UUID, party_id: uuid.UUID) -> int:
    r = await session.execute(
        update(Waitlist)
        .where(
            Waitlist.party_id == party_id,
            Waitlist.guest_id == guest_id,
            Waitlist.status == WaitlistStatus.waiting,
        )
        .values(status=WaitlistStatus.expired)
    )
    return _changed(r)


async def offer_next(session: AsyncSession, tier_id: uuid.UUID) -> list[Booking]:
    """After seats come free, offer them in line order: each person who is next and whose group fits
    gets a held booking for 30 minutes. Someone whose group does not fit keeps their place."""
    tier, party = await _tier_and_party(session, tier_id)
    now = clock.utcnow()
    if party.status != PartyStatus.live or party.end_at is None or party.end_at <= now:
        return []
    if party.booking_mode == BookingMode.request:  # the host approves each guest
        return []
    if tier.sale_ends_at is not None and tier.sale_ends_at <= now:
        return []
    waiting = (
        await session.scalars(
            select(Waitlist)
            .where(Waitlist.tier_id == tier_id, Waitlist.status == WaitlistStatus.waiting)
            .order_by(Waitlist.created_at, Waitlist.id)
        )
    ).all()
    offered: list[Booking] = []
    fees = await fees_for_host(session, party.host_id)
    active = set(
        (
            await session.scalars(
                select(Profile.user_id).where(
                    Profile.user_id.in_({e.guest_id for e in waiting}),
                    Profile.status == ProfileStatus.active,
                )
            )
        ).all()
    )
    for entry in waiting:
        if entry.guest_id not in active:  # suspended or deleted since they joined the line
            entry.status = WaitlistStatus.expired
            continue
        if await _seats_left(session, tier_id) < entry.quantity:
            continue
        q = quote(
            tier.price_paise,
            entry.quantity,
            fee_bps=fees.guest_fee_bps,
            commission_bps=fees.host_commission_bps,
        )
        free = q.total_charge_paise == 0
        booking = Booking(
            party_id=party.id,
            tier_id=tier_id,
            guest_id=entry.guest_id,
            quantity=entry.quantity,
            amount_paise=q.ticket_paise,
            fee_paise=q.fee_paise,
            commission_bps=fees.host_commission_bps,
            status=BookingStatus.confirmed if free else BookingStatus.pending_payment,
            hold_expires_at=None if free else now + OFFER_HOLD,
        )
        try:
            async with session.begin_nested():
                session.add(booking)
        except IntegrityError:  # they booked another way meanwhile: drop them from the line
            entry.status = WaitlistStatus.expired
            continue
        if not await (_sell_now if free else _hold)(session, tier_id, entry.quantity):
            raise ApiError(
                409, "sold_out", "Not enough seats left."
            )  # unreachable: we just checked
        entry.status = WaitlistStatus.converted if free else WaitlistStatus.offered
        entry.offer_expires_at = booking.hold_expires_at
        await _notify(
            session, entry.guest_id, NotificationKind.waitlist_offer,
            title=party.title, booking_id=str(booking.id),
        )  # fmt: skip
        offered.append(booking)
    await session.flush()
    return offered
