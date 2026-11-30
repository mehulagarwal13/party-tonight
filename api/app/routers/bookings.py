import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.security import AuthUser
from app.models.booking import Waitlist
from app.models.enums import WaitlistStatus
from app.schemas.bookings import (
    BookIn,
    BookingDetail,
    BookingOut,
    PayOut,
    RefundPreviewOut,
    WaitlistIn,
    WaitlistOut,
)
from app.services import bookings, guest_bookings, payments, refunds
from app.services.verification import VerifiedUser

router = APIRouter(tags=["bookings"])


@router.post("/bookings", status_code=201)
async def book(body: BookIn, user: VerifiedUser, session: DbSession) -> BookingDetail:
    booking = await bookings.create_booking(
        session, user.id, body.tier_id, body.quantity, body.note, body.promo_code
    )
    return await guest_bookings.booking_detail(session, booking.id, user.id)


@router.get("/me/bookings")
async def my_bookings(
    user: AuthUser,
    session: DbSession,
    scope: Annotated[Literal["upcoming", "past"], Query()] = "upcoming",
) -> list[BookingOut]:
    return await guest_bookings.my_bookings(session, user.id, scope)


@router.get("/me/bookings/{booking_id}")
async def my_booking(booking_id: uuid.UUID, user: AuthUser, session: DbSession) -> BookingDetail:
    return await guest_bookings.booking_detail(session, booking_id, user.id)


@router.post("/bookings/{booking_id}/pay")
async def pay(booking_id: uuid.UUID, user: AuthUser, session: DbSession) -> PayOut:
    """Opens (or returns) the payment order. The booking is confirmed only by the signed webhook."""
    booking = await guest_bookings.owned_booking(session, booking_id, user.id)
    order = await payments.start_payment(session, booking)
    s = get_settings()
    return PayOut(
        order_id=order.order_id,
        amount_paise=order.amount_paise,
        provider=s.payment_provider,
        key_id=s.razorpay_key_id if s.payment_provider == "razorpay" else None,
    )


@router.get("/me/bookings/{booking_id}/cancel-preview")
async def cancel_preview(
    booking_id: uuid.UUID, user: AuthUser, session: DbSession
) -> RefundPreviewOut:
    await guest_bookings.owned_booking(session, booking_id, user.id)
    p = await refunds.refund_preview(session, booking_id, "guest")
    return RefundPreviewOut(
        ticket_refund_paise=p.ticket_refund_paise,
        fee_refund_paise=p.fee_refund_paise,
        total_paise=p.total_paise,
        percent=p.percent,
    )


@router.post("/me/bookings/{booking_id}/cancel")
async def cancel(booking_id: uuid.UUID, user: AuthUser, session: DbSession) -> BookingDetail:
    await guest_bookings.owned_booking(session, booking_id, user.id)
    await bookings.cancel_booking(session, booking_id, "guest")
    return await guest_bookings.booking_detail(session, booking_id, user.id)


@router.post("/parties/{party_id}/waitlist", status_code=201)
async def join_waitlist(
    party_id: uuid.UUID, body: WaitlistIn, user: VerifiedUser, session: DbSession
) -> WaitlistOut:
    entry = await bookings.join_waitlist(session, user.id, party_id, body.tier_id, body.quantity)
    return WaitlistOut(position=await guest_bookings.waitlist_position(session, entry))


@router.get("/parties/{party_id}/waitlist")
async def my_waitlist_place(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> WaitlistOut:
    entry = (
        await session.scalars(
            select(Waitlist).where(
                Waitlist.party_id == party_id,
                Waitlist.guest_id == user.id,
                Waitlist.status == WaitlistStatus.waiting,
            )
        )
    ).first()
    if entry is None:
        raise ApiError(404, "not_found", "You are not on the waitlist.")
    return WaitlistOut(position=await guest_bookings.waitlist_position(session, entry))


@router.delete("/parties/{party_id}/waitlist", status_code=204)
async def leave_waitlist(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> Response:
    await bookings.leave_waitlist(session, user.id, party_id)
    return Response(status_code=204)
