from pydantic import BaseModel, Field

from app.schemas.party import PartyOut


class CancelIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


class CancelOut(BaseModel):
    party: PartyOut
    guests_cancelled: int
    strike_added: bool
    strikes: int
