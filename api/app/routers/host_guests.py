import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.db import DbSession
from app.models.enums import BookingStatus
from app.schemas.guests import DecisionOut, GuestList
from app.services import bookings, guest_list
from app.services.verification import HostUser, VerifiedUser

router = APIRouter(prefix="/host", tags=["host"])


@router.get("/parties/{party_id}/guests")
async def guests(
    party_id: uuid.UUID,
    user: VerifiedUser,  # the host, or a co-host the host invited (checked in the service)
    session: DbSession,
    status: BookingStatus | None = None,
    q: Annotated[str | None, Query(max_length=40)] = None,
) -> GuestList:
    return await guest_list.list_guests(session, user.id, party_id, status=status, q=q)


@router.post("/bookings/{booking_id}/approve")
async def approve(booking_id: uuid.UUID, user: HostUser, session: DbSession) -> DecisionOut:
    booking = await guest_list.request_for_host(session, user.id, booking_id)
    updated = await bookings.approve_request(session, booking.id, user.id)
    return DecisionOut(booking_id=updated.id, status=updated.status)


@router.post("/bookings/{booking_id}/reject")
async def reject(booking_id: uuid.UUID, user: HostUser, session: DbSession) -> DecisionOut:
    booking = await guest_list.request_for_host(session, user.id, booking_id)
    updated = await bookings.reject_request(session, booking.id, user.id)
    return DecisionOut(booking_id=updated.id, status=updated.status)
