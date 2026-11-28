import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import ACTIVE_STATUSES, Booking
from app.models.enums import NotificationKind, PartyStatus
from app.models.profile import Profile
from app.schemas.cancel import CancelOut
from app.services import bookings, notifications, parties


async def cancel_all_bookings(session: AsyncSession, party, reason: str) -> list[Booking]:  # type: ignore[no-untyped-def]
    """Cancel every active booking of a party as the host would (seats freed, full refund, guest
    told). Shared by the host's own cancel and the admin take-down."""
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
    parties.set_status(party, PartyStatus.cancelled)
    party.cancelled_at, party.cancel_reason = now, reason

    profile = await session.get(Profile, host_id)
    assert profile is not None
    strike = bool(affected)  # a strike only when guests were let down
    if strike:
        profile.strikes += 1
    await session.flush()
    return CancelOut(
        party=await parties.to_out(session, party),
        guests_cancelled=len(affected),
        strike_added=strike,
        strikes=profile.strikes,
    )
