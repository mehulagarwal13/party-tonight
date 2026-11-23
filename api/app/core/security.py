from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.errors import ApiError

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    role: str | None  # app_metadata.role; only the service role can set it
    claims: dict[str, Any]


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    # Keys are cached for 10 min; an unknown `kid` triggers one refetch (key rotation).
    url = f"{get_settings().supabase_url}/auth/v1/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=600)


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    """Verify the Supabase access token (ES256 via JWKS) and return the caller."""
    if creds is None:
        raise ApiError(401, "not_authenticated", "Sign in to continue.")
    token = creds.credentials
    try:
        # PyJWKClient does blocking network I/O on a cache miss, so keep it off the event loop.
        key = await run_in_threadpool(_jwks().get_signing_key_from_jwt, token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["ES256"],
            audience="authenticated",
            issuer=f"{get_settings().supabase_url}/auth/v1",
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise ApiError(503, "auth_unavailable", "Sign-in is temporarily unavailable.") from exc
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "token_expired", "Your session expired. Sign in again.") from exc
    except jwt.PyJWTError as exc:
        raise ApiError(401, "invalid_token", "Invalid sign-in token.") from exc
    role = (claims.get("app_metadata") or {}).get("role")
    return CurrentUser(id=claims["sub"], role=role, claims=claims)


def require_role(role: str):  # type: ignore[no-untyped-def]
    """Dependency factory: `Depends(require_role("admin"))`."""

    async def check(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role != role:
            raise ApiError(403, "forbidden", "You do not have access to this.")
        return user

    return check
