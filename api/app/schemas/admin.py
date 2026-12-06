import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    PartyStatus,
    PayoutStatus,
    ProfileStatus,
    ReportCategory,
    ReportStatus,
    Role,
    VerificationStatus,
)


class AdminUser(BaseModel):
    id: uuid.UUID
    username: str
    email: str
    full_name: str
    role: Role
    status: ProfileStatus
    verification_status: VerificationStatus
    is_host: bool
    strikes: int
    created_at: datetime


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class AuditRow(BaseModel):
    id: uuid.UUID
    actor: str
    action: str
    target_type: str
    target_id: str
    data: dict[str, Any] | None
    created_at: datetime


class AdminReport(BaseModel):
    id: uuid.UUID
    category: ReportCategory
    details: str
    urgent: bool
    status: ReportStatus
    reporter: str
    subject: str | None
    party_id: uuid.UUID | None
    party_title: str | None
    created_at: datetime
    admin_notes: str | None


class ResolveIn(BaseModel):
    outcome: Literal["resolved", "dismissed"]
    notes: str = Field(min_length=3, max_length=1000)


class AdminPayout(BaseModel):
    id: uuid.UUID
    party_id: uuid.UUID
    party_title: str
    party_status: PartyStatus
    host: str
    amount_paise: int
    status: PayoutStatus
    release_after: datetime
    released_at: datetime | None
    paid_at: datetime | None = None
    payment_reference: str | None = None
    upi: str | None = None  # where to send it (admin only)
    attended: int = 0  # different guests actually checked in
    seats_sold: int = 0
    tds_paise: int = 0
    attempts: int = 0
    last_error: str | None = None
    next_attempt_at: datetime | None = None
    needs_approval: bool = False  # above the automatic ceiling and not yet approved


class RunOut(BaseModel):
    released: int
    paused: int
    held: int = 0


class TakedownOut(BaseModel):
    guests_refunded: int
    strikes: int


class RefundAllOut(BaseModel):
    bookings_refunded: int
    refunded_paise: int


class RefundOut(BaseModel):
    booking_id: uuid.UUID
    refunded_paise: int


class PaidItem(BaseModel):
    payout_id: uuid.UUID
    reference: str = Field(min_length=6, max_length=64, pattern=r"^[A-Za-z0-9._/-]+$")  # bank UTR


class MarkPaidIn(BaseModel):
    items: list[PaidItem] = Field(min_length=1, max_length=200)


class MarkPaidOut(BaseModel):
    paid: int
    skipped: int  # not released, already paid, or an unknown id
