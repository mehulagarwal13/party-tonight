import uuid
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.core.timewin import IST
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, ProfileStatus
from app.models.party import Party, TicketTier
from app.models.profile import Profile
from app.schemas.checkin import CheckInOut, CheckInSummary
from app.services import cohosts
from app.services.profiles import photo_url

EARLY_BY = timedelta(hours=2)  # doors open this long before the start time


def _invalid() -> ApiError:
    # One answer for "no such booking" and "someone else's party": the host learns nothing.
    return ApiError(404, "invalid_ticket", "This ticket is not for your party.")


async def check_in(
    session: AsyncSession,
    host_id: uuid.UUID,
    booking_id: uuid.UUID,
    ticket_version: int | None = None,  # from a scanned QR; None when the host picks from the list
) -> CheckInOut:
    row = (
        await session.execute(
            select(Booking, Party, Profile, TicketTier.name)
            .join(Party, Party.id == Booking.party_id)
            .join(Profile, Profile.user_id == Booking.guest_id)
            .join(TicketTier, TicketTier.id == Booking.tier_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None or not await cohosts.is_staff(session, host_id, row[1]):
        raise _invalid()
    booking, party, guest, tier_name = row
    name = guest.full_name.split()[0]

    if ticket_version is not None and ticket_version != booking.ticket_version:
        raise ApiError(
            409, "ticket_replaced",
            "This ticket was passed on. Ask the new owner to show their current ticket.",
        )  # fmt: skip
    if party.status != PartyStatus.live:
        raise ApiError(409, "party_not_live", "This party is not running.")
    if guest.status != ProfileStatus.active:
        raise ApiError(
            409, "guest_suspended", f"{name}'s account is suspended: do not let them in."
        )
    if booking.status == BookingStatus.checked_in:
        when = (  # India time: that is the clock the host is looking at
            booking.checked_in_at.astimezone(IST).strftime("%-I:%M %p")
            if booking.checked_in_at
            else "earlier"
        )
        raise ApiError(409, "already_checked_in", f"{name} was already checked in ({when}).")
    if booking.status != BookingStatus.confirmed:
        raise ApiError(409, "not_confirmed", f"{name} does not have a confirmed booking.")
    now = clock.utcnow()
    if party.start_at is None or party.end_at is None:
        raise ApiError(409, "party_not_live", "This party is not running.")
    if now < party.start_at - EARLY_BY:
        raise ApiError(409, "too_early", "Check-in opens 2 hours before the start.")
    if now > party.end_at:
        raise ApiError(409, "ended", "This party has ended.")

    # The one atomic step: only one caller can flip confirmed -> checked_in, so a ticket is
    # used once even if it is scanned twice at the same instant. Never read-then-write.
    flipped = cast(
        "CursorResult[Any]",
        await session.execute(
            update(Booking)
            .where(Booking.id == booking.id, Booking.status == BookingStatus.confirmed)
            .values(status=BookingStatus.checked_in, checked_in_at=now)
        ),
    )
    if flipped.rowcount == 0:
        raise ApiError(409, "already_checked_in", f"{name} was already checked in.")
    return CheckInOut(
        booking_id=booking.id,
        guest_first_name=name,
        guest_photo_url=photo_url(guest),
        quantity=booking.quantity,
        companions=booking.companions or [],
        tier_name=tier_name,
        checked_in_at=now,
    )


async def summary(session: AsyncSession, host_id: uuid.UUID, party_id: uuid.UUID) -> CheckInSummary:
    await cohosts.staff_party(session, host_id, party_id)
    rows = await session.execute(
        select(Booking.status, func.sum(Booking.quantity))
        .where(
            Booking.party_id == party_id,
            Booking.status.in_([BookingStatus.confirmed, BookingStatus.checked_in]),
        )
        .group_by(Booking.status)
    )
    people = {status: int(total) for status, total in rows.all()}
    checked_in = people.get(BookingStatus.checked_in, 0)
    return CheckInSummary(
        checked_in=checked_in, expected=checked_in + people.get(BookingStatus.confirmed, 0)
    )
