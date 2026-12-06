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


class PayoutStep(BaseModel):
    label: str
    at: datetime | None  # when it happened (or, for a step still to come, when it is due)
    done: bool


class HostPayout(BaseModel):
    party_id: uuid.UUID
    party_title: str
    amount_paise: int
    status: str  # held | paused | released | processing | paid | failed
    note: str  # plain words for the host: why it is waiting, or when it was sent
    release_after: datetime
    paid_at: datetime | None
    reference: str | None
    tds_paise: int = 0  # section 194-O tax kept back; amount_paise minus this is what arrives
    net_paise: int = 0
    timeline: list[PayoutStep] = []
