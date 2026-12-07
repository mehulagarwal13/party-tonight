import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import Role, VerificationStatus
from app.schemas.points import LevelOut

Gender = Literal["female", "male", "non_binary", "prefer_not_to_say"]


class MeOut(BaseModel):
    """The signed-in user's own profile (private fields included)."""

    id: uuid.UUID
    email: str
    role: Role
    username: str
    full_name: str
    dob: date
    gender: Gender | None
    bio: str
    interests: list[str]
    city: str | None
    photo_url: str | None
    is_host: bool
    verification_status: VerificationStatus
    phone_verified: bool
    email_verified: bool = False
    email_notifications: bool = True
    whatsapp_alerts: bool = False
    whatsapp_available: bool = False  # WhatsApp is set up on our side
    share_going: bool = True
    rating_avg: float
    rating_count: int
    strikes: int


class ProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=100)
    gender: Gender | None = None
    bio: str | None = Field(default=None, max_length=500)
    interests: list[str] | None = Field(default=None, max_length=10)
    city: str | None = Field(default=None, max_length=60)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        """A blank name broke every screen and job that shows a first name."""
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Enter your name")
        return v

    @field_validator("interests")
    @classmethod
    def _interests(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        clean = list(dict.fromkeys(i.strip() for i in v if i.strip()))  # trim, drop dupes
        if any(len(i) > 30 for i in clean):
            raise ValueError("Each interest must be 30 characters or fewer")
        return clean


class PublicProfileOut(BaseModel):
    """What anyone may see. Never dob, full name, email, phone or strikes."""

    username: str
    first_name: str
    photo_url: str | None
    age_range: str
    bio: str
    interests: list[str]
    city: str | None
    is_host: bool
    rating_avg: float
    rating_count: int
    verified: bool = False  # our team checked this person's identity (a yes/no only)
    followers: int = 0  # people who follow this host
    level: LevelOut | None = None  # from points; None for someone who opted out of the leaderboard
    badges: list[str] = []
    superhost: bool = False  # titles of the badges earned; empty for someone who opted out


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)
