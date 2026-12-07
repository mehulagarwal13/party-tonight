import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import ACTIVE_STATUSES, Booking, Waitlist
from app.models.enums import (
    BookingStatus,
    NotificationKind,
    PartyStatus,
    PaymentStatus,
    RefundReason,
    WaitlistStatus,
)
from app.models.party import Party
from app.models.payment import Payment
from app.models.profile import Profile
from app.schemas.cancel import CancelOut
from app.services import bookings, notifications, parties, promotions, refunds
from app.services.audit import write_audit

CANCEL_STRIKE = "party.cancel_strike"  # a host cancelled a party that had guests


async def cancel_all_bookings(session: AsyncSession, party: Party, reason: str) -> list[Booking]:
    """Cancel a party and everything on it: seats freed, every guest fully refunded and told.

    The party is marked cancelled FIRST, so cancelling one guest can never offer their seat to the
    waitlist. Shared by the host's own cancel, the admin take-down and host suspension."""
    now = clock.utcnow()
    parties.set_status(party, PartyStatus.cancelled)
    party.cancelled_at, party.cancel_reason = now, reason
    await session.execute(
        update(Waitlist)
        .where(
            Waitlist.party_id == party.id,
            Waitlist.status.in_([WaitlistStatus.waiting, WaitlistStatus.offered]),
        )
        .values(status=WaitlistStatus.expired)
    )
    await session.flush()
    affected = (
        await session.scalars(
            select(Booking)
            .where(Booking.party_id == party.id, Booking.status.in_(ACTIVE_STATUSES))
            .order_by(Booking.created_at, Booking.id)
        )
    ).all()
    for booking in affected:
        await bookings.cancel_booking(session, booking.id, by="host")
        await notifications.send_notification(
            session,
            booking.guest_id,
            NotificationKind.booking_cancelled,
            {"party_id": str(party.id), "title": party.title, "reason": reason, "by": "host"},
        )
    # Guests who cancelled earlier for a part-refund get the rest back: the party never happened.
    topped_up = (
        await session.scalars(
            select(Booking.id)
            .join(Payment, Payment.booking_id == Booking.id)
            .where(
                Booking.party_id == party.id,
                Booking.status == BookingStatus.cancelled_by_guest,
                Payment.status.in_([PaymentStatus.captured, PaymentStatus.partially_refunded]),
            )
            .distinct()
        )
    ).all()
    for booking_id in topped_up:
        await refunds.refund_booking(session, booking_id, RefundReason.host_cancel)
        earlier = await session.get(Booking, booking_id)
        if earlier is not None:  # the party never happened: credit and code come back too
            await promotions.release(session, earlier)
    return list(affected)


async def cancel_party(
    session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID, reason: str
) -> CancelOut:
    """Cancel a party that has not started. Everything happens in one transaction: if refunding
    any guest fails, nothing is cancelled and no strike is given."""
    party = await parties._owned(session, host_id, party_id)
    if party.status not in (PartyStatus.live, PartyStatus.in_review):
        raise ApiError(409, "not_cancellable", "Only a live or in-review party can be cancelled.")
    now = clock.utcnow()
    if party.status == PartyStatus.live and party.start_at is not None and party.start_at <= now:
        raise ApiError(409, "already_started", "A party that has started cannot be cancelled.")

    affected = await cancel_all_bookings(session, party, reason)

    profile = await session.get(Profile, host_id)
    assert profile is not None
    strike = bool(affected)  # a strike only when guests were let down
    if strike:
        profile.strikes += 1
        # kept apart from cancellations by us (take-downs, unreviewed pulls): Superhost counts these
        await write_audit(
            session, host_id, CANCEL_STRIKE, "party", party.id, {"guests": len(affected)}
        )
    await session.flush()
    return CancelOut(
        party=await parties.to_out(session, party),
        guests_cancelled=len(affected),
        strike_added=strike,
        strikes=profile.strikes,
    )
