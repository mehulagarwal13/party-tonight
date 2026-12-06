import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.consent import ConsentKind


class SectionOut(BaseModel):
    heading: str
    body: str


class FieldOut(BaseModel):
    key: str
    label: str
    type: str  # check | choice | text
    options: list[dict[str, str]] = []  # {"value", "label"} for a choice


class DocumentOut(BaseModel):
    kind: ConsentKind
    version: str
    title: str
    party_id: uuid.UUID | None
    sections: list[SectionOut]
    fields: list[FieldOut]
    text: str
    sha256: str
    signed: bool  # the signed-in person already signed exactly this text


class SignIn(BaseModel):
    kind: ConsentKind
    party_id: uuid.UUID | None = None
    version: str = Field(max_length=30)
    text_sha256: str = Field(min_length=64, max_length=64)  # the hash of the text the person saw
    signed_name: str = Field(min_length=1, max_length=100)
    acknowledged: dict[str, bool] = {}  # field key -> ticked
    choices: dict[str, str] = Field(default={}, max_length=10)  # choice and text fields


class ConsentOut(BaseModel):
    id: uuid.UUID
    kind: ConsentKind
    version: str
    title: str
    party_id: uuid.UUID | None
    party_title: str | None
    signed_name: str
    accepted_at: datetime
    text: str
    sha256: str
    answers: dict[str, Any]


class AdminConsentOut(ConsentOut):
    user_id: uuid.UUID
    username: str
    ip: str | None
    user_agent: str | None
