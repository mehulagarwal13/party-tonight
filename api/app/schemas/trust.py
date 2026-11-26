import re
import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import VerificationStatus


class DeclareIn(BaseModel):
    dob: date


class VerificationOut(BaseModel):
    status: VerificationStatus
    reason: str | None = None
    phone_verified: bool = False


class OtpRequestIn(BaseModel):
    phone: str = Field(min_length=8, max_length=20)


class OtpVerifyIn(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    code: str = Field(pattern=r"^\d{6}$")


class OnboardIn(BaseModel):
    payout_handle: str = Field(min_length=3, max_length=100)  # a UPI id such as name@bank
    agreement: bool

    @field_validator("payout_handle")
    @classmethod
    def _upi(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{2,}@[A-Za-z]{2,}", v):
            raise ValueError("Enter a UPI id like name@bank")
        return v

    @field_validator("agreement")
    @classmethod
    def _agreed(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the host agreement")
        return v


class PendingVerification(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    declared_dob: date
    requested_at: datetime


class DecisionIn(BaseModel):
    reason: str = Field(default="", max_length=500)
