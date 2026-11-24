from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

IST = timezone(timedelta(hours=5, minutes=30))
When = Literal["tonight", "weekend", "next_week"]


def _at(d: datetime, hour: int) -> datetime:
    return d.replace(hour=hour, minute=0, second=0, microsecond=0)


def window(when: When, now: datetime) -> tuple[datetime | None, datetime]:
    """(start, end) in UTC for the feed tabs, judged in IST. A party matches when its start
    is at or after `start` (None = no lower bound) and before `end`.

    tonight:   anything starting before 6 AM tomorrow (parties already under way still count).
    weekend:   Friday 6 PM to Monday 6 AM (the current one until it ends, then the next).
    next_week: Monday 00:00 to the following Monday 00:00.
    """
    local = now.astimezone(IST)
    if when == "tonight":
        end = _at(local, 6)
        if end <= local:
            end += timedelta(days=1)
        return None, end.astimezone(UTC)
    if when == "weekend":
        friday = _at(local - timedelta(days=(local.weekday() - 4) % 7), 18)
        if friday + timedelta(hours=60) <= local:  # this weekend is over: use the next one
            friday += timedelta(days=7)
        return friday.astimezone(UTC), (friday + timedelta(hours=60)).astimezone(UTC)
    monday = _at(local + timedelta(days=7 - local.weekday()), 0)
    return monday.astimezone(UTC), (monday + timedelta(days=7)).astimezone(UTC)
