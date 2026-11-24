from datetime import date
from typing import Annotated

from fastapi import Depends

from app.core.security import CurrentUser, get_current_user


def age_years(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


async def require_verified(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> CurrentUser:
    """Dependency for booking and host onboarding: caller must be verified and 18+.

    STUB (C4 makes it real): today it only requires a signed-in user.
    Real version raises 403 `not_verified` / `underage` and never exposes ID data.
    """
    return user
