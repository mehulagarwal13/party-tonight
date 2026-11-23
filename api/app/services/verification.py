from fastapi import Depends

from app.core.security import CurrentUser, get_current_user


async def require_verified(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Dependency for booking and host onboarding: caller must be KYC-verified and 18+.

    STUB (C10 makes it real): today it only requires a signed-in user.
    Real version raises 403 `not_verified` / `underage` and never exposes ID data.
    """
    return user
