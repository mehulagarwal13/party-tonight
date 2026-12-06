import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core import clock
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.models.profile import Profile
from app.models.promo import PromoCode
from app.schemas.promo import (
    CreditEntryOut,
    PromoIn,
    PromoOut,
    PromoPatch,
    QuoteIn,
    QuoteOut,
    WalletOut,
)
from app.services import bookings, offers, promotions
from app.services.pricing import fees_for_host, quote
from app.services.verification import HostUser

router = APIRouter(tags=["promos"])
_tries = RateLimiter(limit=40, window=3600)  # per person: codes cannot be guessed at speed


def to_out(row: PromoCode) -> PromoOut:
    return PromoOut(
        id=row.id, code=row.code, kind=row.kind, value=row.value, max_uses=row.max_uses,
        used=row.used, party_id=row.party_id, first_booking_only=row.first_booking_only,
        expires_at=row.expires_at, active=row.active, platform_funded=row.host_id is None,
    )  # fmt: skip


@router.post("/bookings/quote")
async def price_check(body: QuoteIn, user: AuthUser, session: DbSession) -> QuoteOut:
    """What a booking would cost with this code and my credit. Changes nothing."""
    if body.promo_code:
        _tries.hit(str(user.id))
    tier, party = await bookings._tier_and_party(session, body.tier_id)
    now = clock.utcnow()
    bookings._require_bookable(party, now)
    price = await promotions.price_booking(
        session, user.id, party, tier.price_paise, body.quantity, body.promo_code, now
    )
    fees = await fees_for_host(session, party.host_id)
    q = quote(
        price.ticket_paise, 1, fee_bps=fees.guest_fee_bps, commission_bps=fees.host_commission_bps
    )
    message = offers.applied_message(price.offer_paise) if price.offer else None
    if message and body.promo_code and body.promo_code.strip():
        message += " (better than your code)"
    return QuoteOut(
        list_paise=price.list_paise, promo_paise=price.promo_paise,
        credit_paise=price.credit_paise, ticket_paise=q.ticket_paise, fee_paise=q.fee_paise,
        total_paise=q.total_charge_paise, code=price.promo.code if price.promo else None,
        offer_paise=price.offer_paise, offer_title=price.offer.title if price.offer else None,
        offer_message=message,
        original_total_paise=price.list_paise
        + quote(price.list_paise, 1, fee_bps=fees.guest_fee_bps, commission_bps=0).fee_paise,
    )  # fmt: skip


@router.get("/me/wallet")
async def my_wallet(user: AuthUser, session: DbSession) -> WalletOut:
    profile, entries = await promotions.wallet(session, user.id)
    invited = await session.scalar(select(func.count()).where(Profile.referred_by == user.id))
    rewarded = await session.scalar(
        select(func.count()).where(
            Profile.referred_by == user.id, Profile.referral_rewarded_at.is_not(None)
        )
    )
    assert profile.referral_code is not None
    return WalletOut(
        balance_paise=profile.credit_paise, referral_code=profile.referral_code,
        reward_paise=get_settings().referral_reward_paise,
        invited=int(invited or 0), rewarded=int(rewarded or 0),
        entries=[
            CreditEntryOut(
                delta_paise=e.delta_paise, reason=e.reason, note=e.note, created_at=e.created_at
            )
            for e in entries
        ],
    )  # fmt: skip


@router.get("/host/promo-codes")
async def my_codes(user: HostUser, session: DbSession) -> list[PromoOut]:
    return [to_out(r) for r in await promotions.list_codes(session, user.id)]


@router.post("/host/promo-codes", status_code=201)
async def make_code(body: PromoIn, user: HostUser, session: DbSession) -> PromoOut:
    if body.kind.value == "flat" and body.value > 5_000_000:
        raise ApiError(
            422, "validation_error", "That is more than any ticket.", {"value": "Too big"}
        )
    row = await promotions.create_code(
        session, host_id=user.id, code=body.code, kind=body.kind, value=body.value,
        max_uses=body.max_uses, party_id=body.party_id,
        first_booking_only=body.first_booking_only, expires_at=body.expires_at,
    )  # fmt: skip
    return to_out(row)


@router.patch("/host/promo-codes/{code_id}")
async def switch_code(
    code_id: uuid.UUID, body: PromoPatch, user: HostUser, session: DbSession
) -> PromoOut:
    return to_out(await promotions.set_active(session, code_id, body.active, user.id))
