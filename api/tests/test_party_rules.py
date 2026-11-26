from datetime import UTC, datetime

import pytest

from app.core.timewin import IST
from app.models.enums import AlcoholPolicy
from app.services.party_rules import (
    FIRST_TIME_CAP,
    MAX_CAPACITY,
    capacity_cap,
    late_night_warning,
    locked_changes,
    min_age_for,
)


@pytest.mark.parametrize(
    "alcohol,age",
    [
        (AlcoholPolicy.none, 18),
        (AlcoholPolicy.byob, 21),
        (AlcoholPolicy.licensed_venue, 25),
        (AlcoholPolicy.served, 25),
    ],
)
def test_min_age_follows_the_alcohol_policy(alcohol, age):
    assert min_age_for(alcohol) == age


def test_capacity_cap():
    assert capacity_cap(True) == FIRST_TIME_CAP == 30
    assert capacity_cap(False) == MAX_CAPACITY == 150


CURRENT = {
    "title": "Old",
    "start_at": 1,
    "description": "d",
    "min_age": 18,
    "full_address": "a",
    "vibe_tags": ["chill"],
}


def test_nothing_is_locked_before_the_first_booking():
    assert (
        locked_changes(CURRENT, {"title": "New", "start_at": 2, "min_age": 21}, has_sales=False)
        == []
    )


def test_locked_fields_reject_real_changes_after_sales():
    changes = {"title": "New", "start_at": 2, "min_age": 21, "full_address": "b"}
    assert locked_changes(CURRENT, changes, has_sales=True) == [
        "full_address",
        "min_age",
        "start_at",
        "title",
    ]


def test_sending_the_same_value_is_not_a_change():
    assert locked_changes(CURRENT, {"title": "Old", "start_at": 1}, has_sales=True) == []


def test_always_editable_fields_stay_open_after_sales():
    changes = {
        "description": "new text",
        "vibe_tags": ["techno"],
        "rules": ["x"],
        "dress_code": "y",
        "playlist_url": "https://z",
        "address_notes": "n",
    }
    assert locked_changes(CURRENT, changes, has_sales=True) == []


@pytest.mark.parametrize(
    "hour,minute,warns",
    [
        (23, 0, False),
        (0, 59, False),
        (1, 0, False),
        (1, 1, True),
        (3, 30, True),
        (5, 59, True),
        (6, 0, False),
        (12, 0, False),
    ],
)
def test_late_night_warning_in_ist(hour, minute, warns):
    end = datetime(2026, 12, 20, hour, minute, tzinfo=IST)
    assert (late_night_warning(end.astimezone(UTC)) is not None) is warns
    assert late_night_warning(None) is None
