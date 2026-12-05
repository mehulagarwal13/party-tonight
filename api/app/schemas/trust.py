import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import VerificationStatus

IdType = Literal["aadhaar", "passport", "driving_licence", "voter_id", "pan"]


class DeclareIn(BaseModel):
    dob: date
    id_type: IdType | None = None
    id_number: str | None = Field(default=None, min_length=6, max_length=30)


class VerificationOut(BaseModel):
    status: VerificationStatus
    reason: str | None = None
    phone_verified: bool = False
    challenge: str | None = None  # the code to write on paper and hold in the selfie
    id_photo: bool = False
    selfie: bool = False
    method: str = "face"  # how this site verifies people: "face" or "id"
    email_verified: bool = False
    has_profile_photo: bool = False  # the face check compares with it, so it comes first
    face_ready: bool = True  # false when an admin looks at every selfie instead of the machine


class FaceStartOut(BaseModel):
    challenge_id: uuid.UUID
    steps: list[str]  # the photos to take, in order: straight, then a turn each way
    expires_in_seconds: int


class FaceResultOut(BaseModel):
    status: str  # verified | pending
    message: str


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
    id_type: str | None = None
    id_last4: str | None = None  # compare with the number on the photo
    challenge: str | None = None
    id_photo: bool = False
    selfie: bool = False
    phone_verified: bool = False
    account_age_days: int = 0
    method: str = "id"
    face_score: float | None = None
    profile_photo_url: str | None = None  # next to the selfie, to compare
    flags: list[str] = []  # reasons for the reviewer to look harder


class DecisionIn(BaseModel):
    reason: str = Field(default="", max_length=500)
