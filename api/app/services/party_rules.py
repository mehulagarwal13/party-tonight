"""Listing rules as pure functions (no database), so every rule is easy to test."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from app.core.timewin import IST
from app.models.enums import AlcoholPolicy

FIRST_TIME_CAP = 30  # a host with no live or completed party yet
MAX_CAPACITY = 150
LEAD_TIME_HOURS = 2  # a listing must start at least this far ahead when submitted
MIN_AGE_FOR = {
    AlcoholPolicy.none: 18,
    AlcoholPolicy.byob: 21,
    AlcoholPolicy.licensed_venue: 25,
    AlcoholPolicy.served: 25,
}

# Once guests have booked (or asked to), these cannot change: they are what the guest agreed to.
# Always editable: description, vibe tags, rules, dress code, playlist, address notes, photos.
LOCKED_AFTER_SALES = frozenset(
    {
        "title",
        "type",
        "venue_type",
        "start_at",
        "end_at",
        "area_label",
        "lat",
        "lng",
        "full_address",
        "min_age",
        "alcohol_policy",
        "food",
        "booking_mode",
        "gender_mode",
        "cancellation_policy",
    }
)


def min_age_for(alcohol: AlcoholPolicy) -> int:
    return MIN_AGE_FOR[alcohol]


def capacity_cap(first_time: bool) -> int:
    return FIRST_TIME_CAP if first_time else MAX_CAPACITY


def locked_changes(
    current: Mapping[str, Any], changes: Mapping[str, Any], *, has_sales: bool
) -> list[str]:
    """Names of fields the request tries to change although they are locked.

    Sending the value a field already has is not a change (the wizard saves a whole step at once).
    """
    if not has_sales:
        return []
    return sorted(f for f in LOCKED_AFTER_SALES & changes.keys() if changes[f] != current.get(f))


def late_night_warning(end_at: datetime | None) -> str | None:
    """A warning (not an error) when the party runs past 1 AM in India."""
    if end_at is None:
        return None
    local = end_at.astimezone(IST)
    if (local.hour, local.minute) > (1, 0) and local.hour < 6:
        return "This party ends after 1 AM. Check your local noise rules and tell your neighbours."
    return None
