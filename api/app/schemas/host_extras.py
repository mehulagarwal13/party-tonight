import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RepeatIn(BaseModel):
    every: Literal["weekly", "every_two_weeks", "every_four_weeks"]
    count: int = Field(ge=1, le=8)


class CoHostIn(BaseModel):
    username: str = Field(min_length=1, max_length=30)


class StaffMember(BaseModel):
    username: str
    first_name: str
    photo_url: str | None
    accepted: bool


class StaffInvite(BaseModel):
    """A party someone asked me to help with at the door."""

    party_id: uuid.UUID
    title: str
    start_at: datetime | None
    area_label: str | None
    host_first_name: str
    accepted: bool


class AnnouncementIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)


class AnnouncementOut(BaseModel):
    id: uuid.UUID
    text: str
    created_at: datetime


class ChecklistStep(BaseModel):
    key: str
    title: str
    detail: str
    done: bool
    to: str  # where in the app to do it


class Checklist(BaseModel):
    steps: list[ChecklistStep]
    done: int
    total: int


class EarningsRow(BaseModel):
    party_id: uuid.UUID
    title: str
    date: datetime | None
    seats: int
    ticket_paise: int  # what the host's price came to after host-funded discounts
    commission_paise: int
    platform_topup_paise: int  # discounts we paid for, added to the host's payout
    net_paise: int
    tds_paise: int = 0  # section 194-O tax withheld from the payout (part of net_paise)
    payout_status: str  # none | held | paused | released | processing | paid | failed
    paid_at: datetime | None
    reference: str | None


class Earnings(BaseModel):
    fy_label: str  # "2026-27"
    rows: list[EarningsRow]
    ticket_paise: int
    commission_paise: int
    platform_topup_paise: int
    net_paise: int
    tds_paise: int = 0
    paid_paise: int


class SuperhostGoal(BaseModel):
    key: str  # parties | rating | reliable | full_house | verified
    title: str
    text: str
    progress: int  # for `reliable`: parties cancelled this year (at most `target` is fine)
    target: int
    done: bool


class SuperhostOut(BaseModel):
    superhost: bool
    since: datetime | None
    goals: list[SuperhostGoal]  # all done (over the last 12 months) makes a Superhost
    commission_bps: int  # what hosts pay now
    superhost_commission_bps: int  # what a Superhost pays
