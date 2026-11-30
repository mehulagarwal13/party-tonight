import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import PaymentStatus, RefundReason, RefundStatus
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.profile import Profile
from app.models.promo import PromoCode
from app.models.refund import Refund
from app.schemas.receipt import Receipt, RefundLine

PAID = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)
_WHY = {
    RefundReason.guest_cancel: "You cancelled: you get back what the cancellation policy allows.",
    RefundReason.host_cancel: "The host cancelled, so everything you paid is coming back.",
    RefundReason.admin: "Our team refunded this booking.",
    RefundReason.duplicate: "You were charged twice, so the extra payment is coming back.",
}
_STATE = {
    RefundStatus.pending: " It is with your bank; it usually shows in 5 to 7 working days.",
    RefundStatus.processed: " It has been sent back to your original payment method.",
    RefundStatus.failed: " The bank has not taken it yet. We will retry; write to us if it stays.",
}


async def receipt(session: AsyncSession, booking_id: uuid.UUID, guest_id: uuid.UUID) -> Receipt:
    row = (
        await session.execute(
            select(Booking, Party, TicketTier.name, Profile)
            .join(Party, Party.id == Booking.party_id)
            .join(TicketTier, TicketTier.id == Booking.tier_id)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(Booking.id == booking_id)
        )
    ).one_or_none()
    if row is None or row[0].guest_id != guest_id:
        raise ApiError(404, "not_found", "Booking not found.")
    b, party, tier_name, host = row
    payments = (
        await session.scalars(
            select(Payment).where(Payment.booking_id == b.id, Payment.status.in_(PAID))
        )
    ).all()
    refunds = (
        await session.scalars(
            select(Refund).where(Refund.booking_id == b.id).order_by(Refund.created_at)
        )
    ).all()
    code = await session.scalar(select(PromoCode.code).where(PromoCode.id == b.promo_code_id))
    s = get_settings()
    first = min(payments, key=lambda p: p.created_at) if payments else None
    return Receipt(
        number=f"PP-{str(b.id)[:8].upper()}", booking_id=b.id, status=b.status,
        party_title=party.title, start_at=party.start_at,
        host_first_name=host.full_name.split()[0], tier_name=tier_name, quantity=b.quantity,
        list_paise=b.amount_paise + b.discount_paise, discount_paise=b.discount_paise,
        promo_code=code, credit_used_paise=b.credit_used_paise, ticket_paise=b.amount_paise,
        fee_paise=b.fee_paise, total_paise=b.amount_paise + b.fee_paise,
        paid_paise=sum(p.amount_paise for p in payments),
        paid_at=first.created_at if first else None,
        payment_ref=first.gateway_payment_id if first else None,
        refunds=[
            RefundLine(
                amount_paise=r.amount_paise, reason=r.reason, status=r.status,
                created_at=r.created_at, note=(_WHY[r.reason] + _STATE[r.status]).strip(),
            )
            for r in refunds
        ],
        refunded_paise=sum(r.amount_paise for r in refunds if r.status != RefundStatus.failed),
        seller_name=s.invoice_legal_name, seller_gstin=s.invoice_gstin,
        support_email=s.support_email,
    )  # fmt: skip
