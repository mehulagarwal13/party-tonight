from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.adapters.push import push_enabled
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.services import push

router = APIRouter(tags=["push"])
_limit = RateLimiter(limit=20, window=3600)


class PushConfig(BaseModel):
    enabled: bool
    public_key: str | None


class Keys(BaseModel):
    p256dh: str = Field(min_length=10, max_length=200)
    auth: str = Field(min_length=4, max_length=100)


class SubscribeIn(BaseModel):
    endpoint: str = Field(min_length=20, max_length=600)
    keys: Keys


class UnsubscribeIn(BaseModel):
    endpoint: str = Field(min_length=20, max_length=600)


@router.get("/push/config")
async def config() -> PushConfig:
    """Whether phone alerts are switched on, and the public key the browser needs."""
    return PushConfig(
        enabled=push_enabled(),
        public_key=get_settings().vapid_public_key if push_enabled() else None,
    )


@router.post("/me/push", status_code=204)
async def subscribe(
    body: SubscribeIn, request: Request, user: AuthUser, session: DbSession
) -> Response:
    _limit.hit(str(user.id))
    await push.subscribe(
        session, user.id, body.endpoint, body.keys.p256dh, body.keys.auth,
        request.headers.get("user-agent", ""),
    )  # fmt: skip
    return Response(status_code=204)


@router.post("/me/push/unsubscribe", status_code=204)
async def unsubscribe(body: UnsubscribeIn, user: AuthUser, session: DbSession) -> Response:
    await push.unsubscribe(session, user.id, body.endpoint)
    return Response(status_code=204)
