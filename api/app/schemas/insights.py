from datetime import date

from pydantic import BaseModel


class ViewDay(BaseModel):
    day: date
    views: int


class PartyInsights(BaseModel):
    """How a party is doing, in numbers the host can act on."""

    views: int
    views_last_7_days: list[ViewDay]
    saves: int
    questions: int  # guests who wrote to the host
    bookings: int  # bookings that stand
    seats_sold: int
    waitlist: int
    conversion_percent: float  # bookings per 100 views
    tips: list[str]
