from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.models.user import User
from app.services import mailer

router = APIRouter(tags=["email"])
_resend = RateLimiter(limit=5, window=3600)
_confirm = RateLimiter(limit=20, window=3600)


class ConfirmIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class PreferenceIn(BaseModel):
    enabled: bool


@router.post("/me/email/verify/request", status_code=204)
async def send_confirmation(user: AuthUser, session: DbSession) -> Response:
    _resend.hit(str(user.id))
    await mailer.request_email_verification(session, user.id)
    return Response(status_code=204)


@router.post("/auth/email/verify", status_code=204)
async def confirm(body: ConfirmIn, request: Request, session: DbSession) -> Response:
    _confirm.hit(request.client.host if request.client else "unknown")
    await mailer.confirm_email(session, body.token)
    return Response(status_code=204)


@router.put("/me/email-preferences", status_code=204)
async def preferences(body: PreferenceIn, user: AuthUser, session: DbSession) -> Response:
    """Switch booking and payout emails on or off. Sign-in and security emails always go."""
    row = await session.get(User, user.id)
    assert row is not None
    row.email_notifications = body.enabled
    return Response(status_code=204)
