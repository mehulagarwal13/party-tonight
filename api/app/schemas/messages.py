import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class MessageOut(BaseModel):
    id: uuid.UUID
    mine: bool
    body: str
    created_at: datetime


class ThreadOut(BaseModel):
    id: uuid.UUID
    party_id: uuid.UUID
    party_title: str
    party_slug: str | None
    other_first_name: str
    other_photo_url: str | None
    i_am_host: bool
    can_share_contact: (
        bool  # phone numbers, emails and links are allowed once a booking is confirmed
    )
    messages: list[MessageOut]


class ThreadRow(BaseModel):
    id: uuid.UUID
    party_title: str
    other_first_name: str
    other_photo_url: str | None
    i_am_host: bool
    last_message: str
    last_message_at: datetime | None
    unread: int


class ThreadRef(BaseModel):
    id: uuid.UUID | None  # None: no thread yet for this party


class UnreadOut(BaseModel):
    count: int
