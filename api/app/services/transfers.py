"""Names for the other seats, and handing a ticket to someone else.

A transfer is a gift, not a sale: the ticket changes hands once, the old QR code stops working at
once, and the new owner cannot cancel it for money (the refund would go to the person who paid).
"""

import uuid
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import (
    BookingMode,
    BookingStatus,
    NotificationKind,
    PartyStatus,
    ProfileStatus,
    VerificationStatus,
)
from app.models.party import Party
from app.models.profile import Profile
from app.models.user import User
from app.services import blocks, flags
from app.services.blocks import require_clear
from app.services.notifications import send_notification
from app.services.verification import age_gate

TRANSFERS_CLOSE = timedelta(hours=2)  # before the start; after this the ticket stays put


def clean_names(names: list[str], quantity: int) -> list[str]:
    """Names of the OTHER seats: at most quantity - 1, each a short plain name."""
    out = [" ".join(n.split())[:60] for n in names if n and n.strip()]
    if len(out) > quantity - 1:
        raise ApiError(
            422, "validation_error", f"You can name up to {quantity - 1} other guests.",
            {"names": "Too many names"},
        )  # fmt: skip
    return out


async def _own(
    session: AsyncSession, booking_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[Booking, Party]:
    row = (
        await session.execute(
            select(Booking, Party)
            .join(Party, Party.id == Booking.party_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None or row[0].guest_id != user_id:
        raise ApiError(404, "not_found", "Booking not found.")
    return row[0], row[1]


async def set_companions(
    session: AsyncSession, booking_id: uuid.UUID, user_id: uuid.UUID, names: list[str]
) -> Booking:
    booking, party = await _own(session, booking_id, user_id)
    if booking.status not in (
        BookingStatus.requested, BookingStatus.pending_payment, BookingStatus.confirmed,
    ):  # fmt: skip
        raise ApiError(409, "not_editable", "This booking can no longer be changed.")
    if party.end_at is None or party.end_at <= clock.utcnow():
        raise ApiError(409, "not_editable", "This party is over.")
    booking.companions = clean_names(names, booking.quantity)
    await session.flush()
    return booking


async def transfer(
    session: AsyncSession, booking_id: uuid.UUID, user_id: uuid.UUID, to_username: str
) -> Booking:
    await flags.require(session, "transfers", user_id)
    booking, party = await _own(session, booking_id, user_id)
    now = clock.utcnow()
    if booking.status != BookingStatus.confirmed:
        raise ApiError(409, "not_transferable", "Only a confirmed ticket can be sent to someone.")
    if booking.promo_code_id is not None or booking.credit_used_paise > 0 or booking.offer_id:
        raise ApiError(
            409, "not_transferable",
            "A ticket bought with a code, offer or credit cannot be given away: it belongs to you.",
        )  # fmt: skip
    if booking.transferred_at is not None:
        raise ApiError(409, "already_transferred", "A ticket can be handed over only once.")
    if party.status != PartyStatus.live or party.start_at is None:
        raise ApiError(409, "not_transferable", "This party is not open.")
    if party.booking_mode == BookingMode.request:
        raise ApiError(409, "not_transferable", "The host picks each guest at this party.")
    if party.start_at - now < TRANSFERS_CLOSE:
        raise ApiError(409, "too_late", "Tickets can be sent until 2 hours before the start.")
    row = (
        await session.execute(
            select(Profile, User)
            .join(User, User.id == Profile.user_id)
            .where(Profile.username == to_username.strip().lower())
        )
    ).one_or_none()
    # One answer for "no such person" and "cannot receive", so usernames cannot be probed.
    nobody = ApiError(404, "not_found", "We could not send the ticket to that person.")
    if row is None or row[0].status != ProfileStatus.active or row[0].user_id == user_id:
        raise nobody
    if await blocks.between(session, user_id, row[0].user_id):  # not a way round a block
        raise nobody
    recipient, account = row
    if recipient.user_id == party.host_id:
        raise nobody
    if get_settings().enforce_trust_gates and (
        recipient.verification_status != VerificationStatus.verified
        or account.phone_verified_at is None
    ):
        raise ApiError(
            409, "recipient_not_verified", "That person has not verified their account yet."
        )
    age_gate(recipient.dob, party.min_age, now.date())
    await require_clear(session, recipient.user_id, party.host_id)
    sender = await session.get(Profile, user_id)
    try:
        async with session.begin_nested():
            moved = await session.execute(
                update(Booking)
                .where(
                    Booking.id == booking_id, Booking.guest_id == user_id,
                    Booking.status == BookingStatus.confirmed, Booking.transferred_at.is_(None),
                )
                .values(
                    guest_id=recipient.user_id, ticket_version=Booking.ticket_version + 1,
                    transferred_at=now, companions=[],
                )
            )  # fmt: skip
            if cast("CursorResult[Any]", moved).rowcount == 0:
                raise ApiError(409, "not_transferable", "This ticket can no longer be sent.")
    except IntegrityError as exc:  # they already hold a ticket (or this promo code) for the party
        raise ApiError(
            409, "recipient_booked", "That person already has a booking for this party."
        ) from exc
    await session.refresh(booking)
    await send_notification(
        session, recipient.user_id, NotificationKind.ticket_transferred,
        {"name": (sender.full_name.split()[0] if sender else "Someone"), "title": party.title},
    )  # fmt: skip
    return booking
