from datetime import date
from typing import Annotated

from fastapi import Depends

from app.core.errors import ApiError
from app.core.security import CurrentUser, get_current_user


def age_years(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def age_gate(dob: date, min_age: int, on: date) -> None:
    """Raise 403 `underage` unless the person is at least min_age on that date."""
    if age_years(dob, on) < min_age:
        raise ApiError(403, "underage", f"You must be {min_age} or older for this party.")


async def require_verified(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> CurrentUser:
    """Dependency for booking and host onboarding: caller must be verified and 18+.

    STUB (dev-a, S7 makes it real): today it only requires a signed-in user.
    Real version raises 403 `not_verified` / `underage` and never exposes ID data.
    """
    return user
