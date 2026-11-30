import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import BookingStatus, RefundReason, RefundStatus


class RefundLine(BaseModel):
    amount_paise: int
    reason: RefundReason
    status: RefundStatus  # pending: asked of the bank; processed: sent back; failed: we will retry
    created_at: datetime
    note: str  # one plain sentence: what this means for the person


class Receipt(BaseModel):
    number: str
    booking_id: uuid.UUID
    status: BookingStatus
    party_title: str
    start_at: datetime | None
    host_first_name: str
    tier_name: str
    quantity: int
    list_paise: int  # the host's price before any discount
    discount_paise: int
    promo_code: str | None
    credit_used_paise: int
    ticket_paise: int
    fee_paise: int  # the platform's service fee
    total_paise: int  # ticket + fee: what was due
    paid_paise: int  # what the bank actually took
    paid_at: datetime | None
    payment_ref: str | None
    refunds: list[RefundLine]
    refunded_paise: int
    seller_name: str
    seller_gstin: str | None
    support_email: str
