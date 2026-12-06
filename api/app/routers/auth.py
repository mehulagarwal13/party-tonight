from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.core.db import DbSession
from app.core.errors import error_response
from app.core.ratelimit import RateLimiter
from app.schemas.auth import ForgotIn, LoginIn, RefreshIn, RegisterIn, ResetIn, TokenOut
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])

_register_by_ip = RateLimiter(limit=10, window=3600)
_login_by_ip = RateLimiter(limit=30, window=60)
_login_by_email = RateLimiter(limit=8, window=60)
_login_by_account = RateLimiter(
    limit=60, window=3600
)  # all addresses together: slows distributed guessing
_forgot_by_ip = RateLimiter(limit=10, window=3600)
_forgot_by_email = RateLimiter(limit=3, window=3600)
_reset_by_ip = RateLimiter(limit=20, window=3600)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request, session: DbSession) -> TokenOut:
    _register_by_ip.hit(_ip(request))
    return await auth.register(session, body, _ip(request), request.headers.get("user-agent"))


@router.post("/login")
async def login(body: LoginIn, request: Request, session: DbSession) -> TokenOut:
    _login_by_ip.hit(_ip(request))
    _login_by_account.hit(body.email.lower())
    _login_by_email.hit(f"{body.email.lower()}|{_ip(request)}")
    return await auth.login(session, body.email, body.password)


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, request: Request, session: DbSession) -> TokenOut | JSONResponse:
    out = await auth.refresh(session, body.refresh_token)
    if out is None:  # returned, not raised, so a family revoked on reuse is still committed
        return error_response(request, 401, "invalid_token", "Sign in again.")
    return out


@router.post("/logout", status_code=204)
async def logout(body: RefreshIn, session: DbSession) -> Response:
    await auth.logout(session, body.refresh_token)
    return Response(status_code=204)


@router.post("/password/forgot", status_code=204)
async def forgot_password(body: ForgotIn, request: Request, session: DbSession) -> Response:
    _forgot_by_ip.hit(_ip(request))
    _forgot_by_email.hit(
        f"{body.email.lower()}|{_ip(request)}"
    )  # a stranger cannot spend your quota
    await auth.request_password_reset(session, body.email)
    return Response(status_code=204)  # the same answer whether or not the email exists


@router.post("/password/reset", status_code=204)
async def reset_password(body: ResetIn, request: Request, session: DbSession) -> Response:
    _reset_by_ip.hit(_ip(request))
    await auth.reset_password(session, body.token, body.password)
    return Response(status_code=204)
