import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.points import PointReason

Scope = Literal["all", "hosts", "guests"]
Period = Literal["week", "month", "all"]


class LevelOut(BaseModel):
    key: str  # one of the eight collectible tiers, see services/levels.py
    name: str
    min_points: int
    rarity: str  # common | uncommon | rare | epic | legendary


class LeaderRow(BaseModel):
    """Only what is safe to show anyone: never a surname, email or anything private."""

    rank: int
    username: str
    photo_url: str | None
    city: str | None
    level: LevelOut
    points: int
    is_me: bool = False


class MeRank(BaseModel):
    rank: int | None  # None: no points in this window yet
    points: int


class LeaderboardOut(BaseModel):
    scope: Scope
    period: Period
    city: str | None
    period_start: datetime | None
    period_ends_at: datetime | None  # when the board resets; None for all time
    entries: list[LeaderRow]  # the top 50
    me: MeRank | None  # only when signed in
    around: list[LeaderRow]  # the people just above and below me


class HistoryItem(BaseModel):
    points: int
    reason: PointReason
    label: str
    earned_at: datetime


class EarnItem(BaseModel):
    title: str
    points: int
    text: str


class RedeemInfo(BaseModel):
    points_per_rupee: int
    min_points: int
    monthly_cap_points: int
    redeemed_this_month: int
    available: int  # what could be redeemed right now (0 if under the minimum)


class StreakOut(BaseModel):
    weeks: int  # consecutive weeks with a party; still alive if last week had one
    this_week_done: bool
    next_at: int | None  # the next milestone, in weeks
    next_bonus: int | None


class QuestOut(BaseModel):
    key: str
    title: str
    text: str
    progress: int
    target: int
    bonus: int
    done: bool


class BadgeOut(BaseModel):
    key: str
    title: str
    text: str
    progress: int
    target: int
    earned: bool


class MyPointsOut(BaseModel):
    balance: int
    lifetime: int
    hidden: bool
    level: LevelOut
    next_level: LevelOut | None
    points_to_next: int
    progress_pct: int
    rank_all: int | None
    rank_hosts: int | None
    rank_guests: int | None
    history: list[HistoryItem]
    earn_more: list[EarnItem]
    redeem: RedeemInfo
    tiers: list[LevelOut]  # all eight, in order, for the collection
    streak: StreakOut
    quests: list[QuestOut]  # this month's, computed from what happened
    quests_reset_at: datetime
    badges: list[BadgeOut]  # for good, unlike quests: computed from every entry ever


class RedeemIn(BaseModel):
    points: int = Field(ge=100, le=5000, multiple_of=10)


class RedeemOut(BaseModel):
    points_spent: int
    credit_added_paise: int
    balance: int
    credit_balance_paise: int


class VisibilityIn(BaseModel):
    hidden: bool


class VisibilityOut(BaseModel):
    hidden: bool


class AdminPointsIn(BaseModel):
    points: int = Field(ge=-1000, le=1000)
    reason: str = Field(min_length=3, max_length=120)

    @field_validator("points")
    @classmethod
    def _not_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Points cannot be zero")
        return v


class RevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=120)


class AdminPointEntry(BaseModel):
    id: uuid.UUID
    points: int
    reason: PointReason
    label: str
    earned_at: datetime
    note: str


class AdminPointsOut(BaseModel):
    balance: int
    lifetime: int
    entries: list[AdminPointEntry]


class SeasonWinner(BaseModel):
    rank: int
    username: str
    photo_url: str | None
    points: int
    prize_paise: int


class SeasonOut(BaseModel):
    city: str | None  # None: the person has no city set and asked for none
    month: str  # "December 2026"
    ends_at: datetime  # when this month's board closes (India's midnight)
    prizes: list[int]  # paise, for 1st, 2nd and 3rd
    min_points: int
    min_players: int
    players: int  # on this city's board so far this month
    last_month: str
    winners: list[SeasonWinner]  # last month's, in this city
