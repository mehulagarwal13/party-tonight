import uuid

from pydantic import BaseModel, Field

from app.models.enums import ReportCategory, ReportStatus


class ReviewIn(BaseModel):
    party_id: uuid.UUID
    subject: str = Field(min_length=3, max_length=30)  # the person's public username
    stars: int = Field(ge=1, le=5)
    text: str = Field(default="", max_length=500)


class ReviewOut(BaseModel):
    id: uuid.UUID
    stars: int
    subject_rating_avg: float
    subject_rating_count: int


class ReviewableGuest(BaseModel):
    username: str
    first_name: str
    photo_url: str | None


class ReportIn(BaseModel):
    party_id: uuid.UUID | None = None
    subject: str | None = Field(default=None, min_length=3, max_length=30)  # public username
    category: ReportCategory
    details: str = Field(default="", max_length=1000)


class ReportOut(BaseModel):
    id: uuid.UUID
    urgent: bool
    status: ReportStatus
