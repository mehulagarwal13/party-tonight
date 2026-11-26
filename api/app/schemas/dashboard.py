import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import PartyStatus


class DashboardParty(BaseModel):
    id: uuid.UUID
    title: str
    status: PartyStatus
    start_at: datetime | None
    capacity: int | None
    seats_sold: int
    gross_paise: int  # ticket totals of kept bookings (the platform fee is not the host's money)
    expected_payout_paise: int  # gross minus our commission


class DashboardTotals(BaseModel):
    live_parties: int
    upcoming_parties: int
    seats_sold: int
    gross_paise: int
    expected_payout_paise: int
    strikes: int


class Dashboard(BaseModel):
    totals: DashboardTotals
    parties: list[DashboardParty]
