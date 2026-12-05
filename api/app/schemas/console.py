import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.models.enums import BookingStatus, PaymentStatus, ReviewRole
from app.schemas.admin import AdminUser


class AdminBooking(BaseModel):
    id: uuid.UUID
    party_id: uuid.UUID
    party_title: str
    guest: str  # username
    guest_email: str
    status: BookingStatus
    quantity: int
    amount_paise: int  # ticket total after discounts
    fee_paise: int
    payment_status: PaymentStatus | None
    paid_paise: int
    refunded_paise: int
    created_at: datetime


class LedgerRow(BaseModel):
    payment_id: uuid.UUID
    booking_id: uuid.UUID
    party_title: str
    guest: str
    status: PaymentStatus
    amount_paise: int
    refunded_paise: int
    created_at: datetime


class UserBookingRow(BaseModel):
    id: uuid.UUID
    party_title: str
    status: BookingStatus
    amount_paise: int
    created_at: datetime


class AdminUserDetail(AdminUser):
    phone_verified: bool
    email_verified: bool
    city: str | None
    credit_paise: int
    rating_avg: float
    rating_count: int
    bookings: int
    spent_paise: int  # paid minus refunded
    parties_hosted: int
    open_reports_against: int
    reports_filed: int
    open_support_tickets: int
    commission_bps_override: int | None
    override_until: datetime | None
    payout_handle: str | None
    recent_bookings: list[UserBookingRow]


class CreditIn(BaseModel):
    amount_paise: int = Field(ge=100, le=500_000)  # ₹1 to ₹5,000 a time: a typo guard
    reason: str = Field(min_length=5, max_length=500)


class StrikeIn(BaseModel):
    change: int = Field(ge=-1, le=1)
    reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def _not_zero(self) -> "StrikeIn":
        if self.change == 0:
            raise ValueError("change must be 1 or -1")
        return self


class CommissionIn(BaseModel):
    """A launch deal for one host. Send bps and days together; send neither to end the deal."""

    bps: int | None = Field(default=None, ge=0, le=2500)
    days: int | None = Field(default=None, ge=1, le=365)
    reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def _together(self) -> "CommissionIn":
        if (self.bps is None) != (self.days is None):
            raise ValueError("send bps and days together, or neither to end the deal")
        return self


class CommissionOut(BaseModel):
    commission_bps_override: int | None
    override_until: datetime | None


class AdminReview(BaseModel):
    id: uuid.UUID
    party_title: str
    author: str
    subject: str
    role: ReviewRole
    stars: int
    text: str
    created_at: datetime


class JobHealth(BaseModel):
    name: str
    every_seconds: float
    state: str  # ok | late | failing | never
    last_ok_at: datetime | None
    last_error_at: datetime | None
    last_error: str | None
    runs: int


class Health(BaseModel):
    environment: str
    payment_provider: str
    jobs_enabled: bool
    email_configured: bool
    last_webhook_at: datetime | None
    webhooks_24h: int
    emails_pending: int
    emails_failed: int
    last_email_error: str | None
    stale_holds: int  # unpaid holds that should have expired already: the hold job is not running
    open_chargebacks: int
    jobs: list[JobHealth] = []  # each background job: when it last worked, and whether it fails
