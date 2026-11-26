"""Phone verification by a one-time code. The code goes through the OTP sender (the dev console
sender prints it in the server log); only a hash is stored."""

import hashlib
import re
import secrets
import uuid
from datetime import timedelta
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.otp import get_otp_sender
from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.user import User
from app.models.verification import OtpCode

PHONE = re.compile(r"^\+[1-9]\d{7,14}$")  # international format, e.g. +919876543210
CODE_TTL = timedelta(minutes=5)
MAX_ATTEMPTS = 5
MAX_REQUESTS_PER_HOUR = 3
Outcome = Literal["ok", "bad_code", "expired", "locked", "none"]


def _hash(phone: str, code: str) -> str:
    return hashlib.sha256(f"{get_settings().jwt_secret}:{phone}:{code}".encode()).hexdigest()


def _new_code() -> str:
    s = get_settings()
    if s.environment == "dev" and s.otp_dev_code:
        return s.otp_dev_code
    return f"{secrets.randbelow(10**6):06d}"


async def request_code(session: AsyncSession, user_id: uuid.UUID, phone: str) -> None:
    if not PHONE.match(phone):
        raise ApiError(
            422,
            "validation_error",
            "Enter your number with the country code, like +91...",
            {"phone": "Invalid number"},
        )
    now = clock.utcnow()
    sent = (
        await session.execute(
            select(func.count()).where(
                OtpCode.phone == phone, OtpCode.created_at > now - timedelta(hours=1)
            )
        )
    ).scalar_one()
    if sent >= MAX_REQUESTS_PER_HOUR:
        raise ApiError(429, "otp_rate_limited", "Too many codes requested. Try again in an hour.")
    taken = await session.scalar(
        select(User.id).where(
            User.phone == phone, User.phone_verified_at.is_not(None), User.id != user_id
        )
    )
    if taken is not None:
        raise ApiError(409, "phone_in_use", "That number belongs to another account.")
    code = _new_code()
    session.add(
        OtpCode(
            user_id=user_id, phone=phone, code_hash=_hash(phone, code), expires_at=now + CODE_TTL
        )
    )
    await session.flush()
    await get_otp_sender().send(phone, code)


async def check_code(session: AsyncSession, user_id: uuid.UUID, phone: str, code: str) -> Outcome:
    """Returns an outcome instead of raising, so a wrong guess is still counted (an exception
    would roll the counter back). The router turns the outcome into the response."""
    now = clock.utcnow()
    row = (
        await session.scalars(
            select(OtpCode)
            .where(
                OtpCode.user_id == user_id, OtpCode.phone == phone, OtpCode.consumed_at.is_(None)
            )
            .order_by(OtpCode.created_at.desc(), OtpCode.id)
            .limit(1)
        )
    ).first()
    if row is None:
        return "none"
    if row.attempts >= MAX_ATTEMPTS:
        return "locked"
    if row.expires_at <= now:
        return "expired"
    if not secrets.compare_digest(row.code_hash, _hash(phone, code)):
        row.attempts += 1
        await session.flush()
        return "bad_code"
    row.consumed_at = now  # a code works once
    try:
        async with session.begin_nested():
            await session.execute(
                update(User).where(User.id == user_id).values(phone=phone, phone_verified_at=now)
            )
    except IntegrityError as exc:
        raise ApiError(409, "phone_in_use", "That number belongs to another account.") from exc
    await session.flush()
    return "ok"
