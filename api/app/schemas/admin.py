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


class RunOut(BaseModel):
    released: int
    paused: int


class RefundOut(BaseModel):
    booking_id: uuid.UUID
    refunded_paise: int
