import re
from datetime import date

from pydantic import BaseModel, EmailStr, Field, field_validator

_USERNAME = re.compile(r"^[a-z0-9_]{3,30}$")


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    username: str
    full_name: str = Field(min_length=1, max_length=100)
    dob: date
    referral_code: str | None = Field(default=None, max_length=20)  # who invited this person
    accepted_terms: bool  # the Terms and Privacy Policy; the time is stored as our record

    @field_validator("accepted_terms")
    @classmethod
    def _terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the Terms and Privacy Policy")
        return v

    @field_validator("username", mode="before")
    @classmethod
    def _username(cls, v: object) -> object:
        v = v.strip().lower() if isinstance(v, str) else v
        if not isinstance(v, str) or not _USERNAME.match(v):
            raise ValueError("3-30 characters: letters, numbers and underscores only")
        return v

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Enter your name")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int  # seconds until the access token expires
    token_type: str = "bearer"
