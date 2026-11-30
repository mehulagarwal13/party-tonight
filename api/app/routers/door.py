from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.ratelimit import RateLimiter
from app.models.booking import Booking
from app.models.party import Party
from app.models.scan_pass import ScanPass
from app.schemas.checkin import CheckInIn, CheckInOut
from app.schemas.scan_pass import DoorInfo
from app.services import checkin
from app.services.scan_pass import door_pass
from app.services.tickets import parse_ticket

router = APIRouter(prefix="/door", tags=["door"])
_per_pass = RateLimiter(limit=120, window=60)  # a busy door scans a few guests a minute
Door = Annotated[tuple[ScanPass, Party], Depends(door_pass)]


@router.get("/me")
async def info(door: Door, session: DbSession) -> DoorInfo:
    """Which party this door link is for, and how many are in."""
    scan_pass, party = door
    counts = await checkin.summary(session, party.host_id, party.id)
    return DoorInfo(
        party_title=party.title,
        start_at=party.start_at,
        end_at=party.end_at,
        label=scan_pass.label,
        checked_in=counts.checked_in,
        expected=counts.expected,
    )


@router.post("/checkin")
async def scan(body: CheckInIn, door: Door, session: DbSession) -> CheckInOut:
    """The same check-in the host's scanner does, for this one party only."""
    scan_pass, party = door
    _per_pass.hit(str(scan_pass.id))
    parsed = parse_ticket(body.token)
    if parsed is None:
        raise ApiError(400, "invalid_ticket", "That is not a valid ticket.")
    booking_id, version = parsed
    booking = await session.get(Booking, booking_id)
    if booking is None or booking.party_id != party.id:  # another party's ticket: not for this door
        raise ApiError(404, "invalid_ticket", "This ticket is not for your party.")
    return await checkin.check_in(session, party.host_id, booking_id, ticket_version=version)
