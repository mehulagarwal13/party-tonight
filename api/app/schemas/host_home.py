import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class NextPayout(BaseModel):
    amount_paise: int
    on: datetime  # when it is released (or expected to be)
    party_title: str
    status: str  # "expected" before our review, else the payout status


class HostBar(BaseModel):
    """One finished or running party, for the little bar chart."""

    party_id: uuid.UUID
    title: str
    start_at: datetime
    seats_sold: int
    capacity: int | None
    net_paise: int


class HostTrust(BaseModel):
    trusted: bool
    qualifying: int  # parties that earned trust credit
    needed: int


class Attention(BaseModel):
    kind: Literal["requests", "announce", "scan", "payout_handle"]
    party_id: uuid.UUID | None
    title: str  # the party, or empty for account-level items
    count: int  # requests waiting; otherwise 1
    to: str  # where in the app to act


class HostHome(BaseModel):
    month_paise: int  # net of kept bookings on parties that start this month
    paid_paise: int
    waiting_paise: int  # approved or under review, not yet in the bank
    upcoming_paise: int  # net of parties that have not ended and have no payout yet
    next_payout: NextPayout | None
    payout_handle_missing: bool
    trust: HostTrust
    recent: list[HostBar]  # up to 8, oldest first
    attention: list[Attention]
