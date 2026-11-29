import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ScanPassIn(BaseModel):
    label: str = Field(min_length=2, max_length=60)  # who it is for, e.g. "Riya at the gate"


class ScanPassOut(BaseModel):
    id: uuid.UUID
    label: str
    expires_at: datetime
    last_used_at: datetime | None
    uses: int
    revoked: bool


class ScanPassCreated(ScanPassOut):
    token: str  # shown once: the link to send is /door/<token>


class DoorInfo(BaseModel):
    party_title: str
    start_at: datetime | None
    end_at: datetime | None
    label: str
    checked_in: int
    expected: int
