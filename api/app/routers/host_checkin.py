import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.errors import ApiError
from app.models.booking import Booking
from app.schemas.checkin import CheckInIn, CheckInOut, CheckInSummary
from app.services import checkin
from app.services.tickets import parse_ticket
from app.services.verification import VerifiedUser

router = APIRouter(prefix="/host", tags=["host"])


@router.post("/checkin")
async def scan(body: CheckInIn, user: VerifiedUser, session: DbSession) -> CheckInOut:
    """The scanner posts the QR text here."""
    parsed = parse_ticket(body.token)
    if parsed is None:
        raise ApiError(400, "invalid_ticket", "That is not a valid ticket.")
    return await checkin.check_in(session, user.id, parsed[0], ticket_version=parsed[1])


@router.post("/parties/{party_id}/bookings/{booking_id}/check-in")
async def manual(
    party_id: uuid.UUID, booking_id: uuid.UUID, user: VerifiedUser, session: DbSession
) -> CheckInOut:
    """For when scanning fails: the host picks the guest from the list. Same rules as a scan."""
    booking = await session.get(Booking, booking_id)
    if booking is None or booking.party_id != party_id:
        raise ApiError(404, "invalid_ticket", "This ticket is not for your party.")
    return await checkin.check_in(session, user.id, booking_id)


@router.get("/parties/{party_id}/checkin-summary")
async def checkin_summary(
    party_id: uuid.UUID, user: VerifiedUser, session: DbSession
) -> CheckInSummary:
    """For the scanner's "N of M checked in" counter."""
    return await checkin.summary(session, user.id, party_id)
