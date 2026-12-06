import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import BookingStatus


class BookIn(BaseModel):
    tier_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=4)
    note: str | None = Field(default=None, max_length=300)
    promo_code: str | None = Field(default=None, max_length=20)
    companions: list[str] = Field(default=[], max_length=3)  # names of the other seats


class BookingOut(BaseModel):
    id: uuid.UUID
    party_id: uuid.UUID
    party_slug: str
    party_title: str
    status: BookingStatus
    quantity: int
    tier_name: str
    ticket_paise: int
    fee_paise: int
    total_paise: int  # what the guest pays: ticket plus platform fee
    companions: list[str] = []
    discount_paise: int = 0  # already taken off ticket_paise (promo code and credit)
    credit_used_paise: int = 0
    offer_paise: int = 0  # the part of discount_paise that is a platform offer
    hold_expires_at: datetime | None
    seconds_left: int | None  # until the hold ends, from the server's clock (no clock skew)
    request_note: str | None
    start_at: datetime | None
    area_label: str | None
    cover_url: str | None
    created_at: datetime


class AddressOut(BaseModel):
    full_address: str
    address_notes: str


class RefundPreviewOut(BaseModel):
    ticket_refund_paise: int
    fee_refund_paise: int
    total_paise: int
    percent: int


class BookingDetail(BookingOut):
    end_at: datetime | None
    host_first_name: str
    host_username: str
    can_review_host: bool = False  # came to the party, it is over, and not rated yet
    ticket_token: str | None  # the QR text; only once the booking is confirmed
    address: AddressOut | None  # only once the booking is confirmed
    can_cancel: bool
    refund_preview: RefundPreviewOut | None
    cancellation_policy: str
    can_transfer: bool = False
    transferred: bool = False  # handed over by someone else: not refundable by the new owner


class PayOut(BaseModel):
    order_id: str
    amount_paise: int
    provider: str = "mock"  # mock | razorpay: which checkout the web app opens
    key_id: str | None = None  # the public Razorpay key (never the secret)


class WaitlistIn(BaseModel):
    tier_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=4)


class WaitlistOut(BaseModel):
    position: int  # 1 = next in line


class Attendee(BaseModel):
    first_name: str
    photo_url: str | None
    age_range: str
    interests: list[str]
    solo: bool  # booked for one person
    verified: bool = False  # identity checked by our team


class AttendeesOut(BaseModel):
    count: int  # people going (a booking for 2 counts as 2)
    people: list[Attendee]
