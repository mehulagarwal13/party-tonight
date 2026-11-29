import uuid
from datetime import date

from pydantic import BaseModel


class DayPoint(BaseModel):
    day: date
    gmv_paise: int
    bookings: int


class TopRow(BaseModel):
    id: uuid.UUID
    name: str
    sales_paise: int
    seats: int


class Queues(BaseModel):
    """Things waiting for a person on the team, right now."""

    listings_in_review: int
    verifications_waiting: int
    open_reports: int
    urgent_reports: int
    held_payouts: int
    payouts_to_send: int
    payouts_to_send_paise: int
    emails_failing: int


class Metrics(BaseModel):
    days: int
    gmv_paise: int  # what guests paid in the period
    refunded_paise: int
    net_paise: int
    refund_rate_percent: float
    platform_revenue_paise: int  # service fees plus commission on bookings that stand
    bookings: int
    seats: int
    new_users: int
    new_hosts: int
    verified_people: int
    live_parties: int
    parties_completed: int
    paid_out_paise: int
    queues: Queues
    daily: list[DayPoint]
    top_hosts: list[TopRow]
    top_parties: list[TopRow]
