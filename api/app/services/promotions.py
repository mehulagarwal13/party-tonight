"""Discount codes, the credit wallet and referrals.

One rule keeps the money safe: a discount is taken off the booking's ticket amount BEFORE the
booking is stored, so fees, refunds and payouts all work from the discounted price with no special
case. The only extra is a discount WE fund (platform codes, wallet credit): the host is topped up
for it at payout (see payouts.party_money).

Codes and credit are claimed with one conditional UPDATE each (never read-then-write), and handed
back when a booking dies before it was paid.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    CreditReason,
    NotificationKind,
    PartyStatus,
    ProfileStatus,
    PromoKind,
)
from app.models.offer import Offer
from app.models.party import Party
from app.models.profile import Profile
from app.models.promo import CreditEntry, PromoCode
from app.services import flags, offers
from app.services.notifications import send_notification

CREDIT_SHARE = 50  # percent of the ticket the wallet may pay for
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to misread
EARNED = (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)
KEPT = (BookingStatus.requested, BookingStatus.pending_payment, *EARNED)


def _changed(result: Any) -> int:
    return cast("CursorResult[Any]", result).rowcount


@dataclass(frozen=True)
class Price:
    list_paise: int
    promo_paise: int
    credit_paise: int
    promo: PromoCode | None
    offer: Offer | None = None  # an automatic platform offer; never together with a promo code
    offer_paise: int = 0

    @property
    def discount_paise(self) -> int:
        return self.promo_paise + self.offer_paise + self.credit_paise

    @property
    def ticket_paise(self) -> int:
        return self.list_paise - self.discount_paise

    @property
    def platform_paise(self) -> int:
        """The part of the discount we pay for."""
        host_funded = self.promo is not None and self.promo.host_id is not None
        return self.credit_paise + self.offer_paise + (0 if host_funded else self.promo_paise)


def normalise(code: str) -> str:
    return "".join(code.split()).upper()


def promo_discount(kind: PromoKind, value: int, list_paise: int) -> int:
    off = (list_paise * value + 50) // 100 if kind == PromoKind.percent else value
    return min(list_paise, off)


async def _first_booking(session: AsyncSession, guest_id: uuid.UUID) -> bool:
    return (
        await session.scalar(
            select(Booking.id).where(Booking.guest_id == guest_id, Booking.status.in_(EARNED))
        )
    ) is None


async def _check_code(
    session: AsyncSession, code: PromoCode, guest_id: uuid.UUID, party: Party, now: datetime
) -> None:
    bad = ApiError(422, "invalid_promo", "This code is not valid for this party.")
    # Whether a code exists at all is only told apart for codes meant for this party.
    if not code.active:
        raise bad
    if code.host_id is not None and code.host_id != party.host_id:
        raise bad
    if code.party_id is not None and code.party_id != party.id:
        raise bad
    if code.expires_at is not None and code.expires_at <= now:
        raise ApiError(422, "invalid_promo", "This code has expired.")
    if code.max_uses is not None and code.used >= code.max_uses:
        raise ApiError(422, "invalid_promo", "This code has been fully used.")
    if await session.scalar(
        select(Booking.id).where(
            Booking.promo_code_id == code.id, Booking.guest_id == guest_id, Booking.status.in_(KEPT)
        )
    ):
        raise ApiError(422, "invalid_promo", "You have already used this code.")
    if code.first_booking_only and not await _first_booking(session, guest_id):
        raise ApiError(422, "invalid_promo", "This code is for your first booking only.")


async def price_booking(
    session: AsyncSession,
    guest_id: uuid.UUID,
    party: Party,
    price_paise: int,
    quantity: int,
    code: str | None,
    now: datetime,
) -> Price:
    """What this guest would pay. Pure reading: nothing is claimed until `claim`."""
    list_paise = price_paise * quantity
    promo = None
    off = 0
    if code and code.strip():
        promo = await session.scalar(select(PromoCode).where(PromoCode.code == normalise(code)))
        if promo is None:
            raise ApiError(422, "invalid_promo", "This code is not valid for this party.")
        await _check_code(session, promo, guest_id, party, now)
        off = promo_discount(promo.kind, promo.value, list_paise)
    # An offer and a code do not stack: the guest gets whichever saves more (a tie: the offer).
    hit = await offers.best_offer(session, guest_id, party, list_paise, now)
    if hit is not None and hit.paise >= off:
        promo, off = None, 0
    else:
        hit = None
    won = hit.paise if hit else 0
    wallet = await session.scalar(select(Profile.credit_paise).where(Profile.user_id == guest_id))
    credit = min(int(wallet or 0), (list_paise - off - won) * CREDIT_SHARE // 100)
    return Price(list_paise, off, credit, promo, hit.offer if hit else None, won)


async def claim(session: AsyncSession, price: Price, booking: Booking, now: datetime) -> None:
    """Take the code's use, the offer's budget and the wallet money for this booking, atomically.
    A failure raises, and the caller's transaction (with the booking row) is rolled back."""
    if price.offer is not None:
        await offers.claim(session, price.offer, price.offer_paise, booking.guest_id, now)
    if price.promo is not None:
        won = await session.execute(
            update(PromoCode)
            .where(
                PromoCode.id == price.promo.id,
                PromoCode.active.is_(True),
                (PromoCode.max_uses.is_(None)) | (PromoCode.used < PromoCode.max_uses),
            )
            .values(used=PromoCode.used + 1)
        )
        if _changed(won) == 0:
            raise ApiError(422, "invalid_promo", "This code has been fully used.")
    if price.credit_paise:
        spent = await session.execute(
            update(Profile)
            .where(Profile.user_id == booking.guest_id, Profile.credit_paise >= price.credit_paise)
            .values(credit_paise=Profile.credit_paise - price.credit_paise)
        )
        if _changed(spent) == 0:
            raise ApiError(409, "credit_changed", "Your credit changed. Please try again.")
        session.add(
            CreditEntry(
                user_id=booking.guest_id,
                delta_paise=-price.credit_paise,
                reason=CreditReason.spent,
                booking_id=booking.id,
            )  # fmt: skip
        )


async def release(session: AsyncSession, booking: Booking) -> None:
    """Give back a code use and wallet money. Callers run it once, at the moment a booking dies
    (the status change they just won guards that). Safe to call twice: the marker makes the second
    call do nothing, so a code use or credit can never be handed back two times."""
    won = await session.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.released_at.is_(None))
        .values(released_at=clock.utcnow())
    )
    if _changed(won) == 0:
        return
    await offers.release(session, booking)
    if booking.promo_code_id is not None:
        await session.execute(
            update(PromoCode)
            .where(PromoCode.id == booking.promo_code_id, PromoCode.used > 0)
            .values(used=PromoCode.used - 1)
        )
    if booking.credit_used_paise:
        await session.execute(
            update(Profile)
            .where(Profile.user_id == booking.guest_id)
            .values(credit_paise=Profile.credit_paise + booking.credit_used_paise)
        )
        session.add(
            CreditEntry(
                user_id=booking.guest_id,
                delta_paise=booking.credit_used_paise,
                reason=CreditReason.restored,
                booking_id=booking.id,
            )  # fmt: skip
        )


# ---- host and platform codes ----


def _clean_code(code: str) -> str:
    code = normalise(code)
    if not (4 <= len(code) <= 20 and code.isalnum()):
        raise ApiError(
            422,
            "validation_error",
            "Use 4 to 20 letters and numbers.",
            {"code": "4-20 letters/numbers"},
        )
    return code


async def create_code(
    session: AsyncSession,
    *,
    host_id: uuid.UUID | None,
    code: str,
    kind: PromoKind,
    value: int,
    max_uses: int | None,
    party_id: uuid.UUID | None,
    first_booking_only: bool,
    expires_at: datetime | None,
) -> PromoCode:
    if kind == PromoKind.percent and not 1 <= value <= 100:
        raise ApiError(422, "validation_error", "Percent must be 1 to 100.", {"value": "1-100"})
    if party_id is not None:
        party = await session.get(Party, party_id)
        if party is None or (host_id is not None and party.host_id != host_id):
            raise ApiError(404, "not_found", "Party not found.")
    row = PromoCode(
        code=_clean_code(code), host_id=host_id, party_id=party_id, kind=kind, value=value,
        max_uses=max_uses, first_booking_only=first_booking_only, expires_at=expires_at,
    )  # fmt: skip
    try:
        async with session.begin_nested():
            session.add(row)
    except IntegrityError as exc:
        raise ApiError(409, "code_taken", "That code is already in use. Pick another.") from exc
    await session.flush()
    return row


async def set_active(
    session: AsyncSession, code_id: uuid.UUID, active: bool, host_id: uuid.UUID | None
) -> PromoCode:
    row = await session.get(PromoCode, code_id)
    if row is None or (host_id is not None and row.host_id != host_id):
        raise ApiError(404, "not_found", "Code not found.")
    row.active = active
    await session.flush()
    return row


async def list_codes(session: AsyncSession, host_id: uuid.UUID | None) -> list[PromoCode]:
    """A host's own codes, or (host_id None) the platform's."""
    cond = PromoCode.host_id == host_id if host_id else PromoCode.host_id.is_(None)
    return list(
        await session.scalars(select(PromoCode).where(cond).order_by(PromoCode.created_at.desc()))
    )


# ---- referrals ----


async def ensure_referral_code(session: AsyncSession, profile: Profile) -> str:
    if profile.referral_code:
        return profile.referral_code
    for _ in range(8):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        try:
            async with session.begin_nested():
                profile.referral_code = code
        except IntegrityError:
            continue
        await session.flush()
        return code
    raise ApiError(503, "try_again", "Please try again.")


async def attach_referrer(session: AsyncSession, profile: Profile, code: str | None) -> None:
    """At sign-up. An unknown or own code is ignored: it must never block registration."""
    if not code or not code.strip() or not await flags.enabled(session, "referrals"):
        return
    referrer = await session.scalar(
        select(Profile.user_id).where(Profile.referral_code == normalise(code))
    )
    if referrer is not None and referrer != profile.user_id:
        profile.referred_by = referrer


REFERRAL_BATCH = 200


async def reward_referrals(session: AsyncSession, now: datetime) -> int:
    """Pay the reward once the invited person has really come to a finished party with a paid
    ticket. Never when the party's host is one of the two people, never beyond the inviter's cap,
    and only once per invited person (the conditional UPDATE decides). Safe to run repeatedly."""
    s = get_settings()
    if s.referral_reward_paise <= 0 or not await flags.enabled(session, "referrals"):
        return 0
    inviter = aliased(Profile)
    capped = (
        select(Profile.referred_by)
        .where(Profile.referred_by.is_not(None), Profile.referral_rewarded_at.is_not(None))
        .group_by(Profile.referred_by)
        .having(func.count() >= s.referral_max_rewards)
    )
    rows = (
        await session.execute(
            select(Profile.user_id, Profile.referred_by, Party.host_id)
            .join(Booking, Booking.guest_id == Profile.user_id)
            .join(Party, Party.id == Booking.party_id)
            .join(inviter, inviter.user_id == Profile.referred_by)
            .where(
                Profile.referred_by.is_not(None),
                # rows that are skipped below never get marked, so they are left out here or they
                # would fill the batch on every run and nobody else would ever be paid
                Profile.status == ProfileStatus.active,
                inviter.status == ProfileStatus.active,
                Profile.referred_by.not_in(capped),
                Profile.referral_rewarded_at.is_(None),
                Booking.status.in_((BookingStatus.checked_in, BookingStatus.completed)),
                Booking.checked_in_at.is_not(None),
                Booking.amount_paise >= s.referral_min_ticket_paise,
                Party.status == PartyStatus.completed,
                Party.host_id != Profile.user_id,  # skip what can never qualify, so it cannot
                Party.host_id != Profile.referred_by,  # crowd out people who can
            )
            .order_by(Booking.checked_in_at)
            .limit(REFERRAL_BATCH)
        )
    ).all()
    paid = 0
    for referee_id, referrer_id, host_id in rows:
        if referrer_id is None or host_id in (referee_id, referrer_id):
            continue
        referrer = await session.get(Profile, referrer_id)
        if referrer is None or referrer.status != ProfileStatus.active:
            continue
        rewarded = await session.scalar(
            select(func.count()).where(
                Profile.referred_by == referrer_id, Profile.referral_rewarded_at.is_not(None)
            )
        )
        if int(rewarded or 0) >= s.referral_max_rewards:
            continue
        won = await session.execute(
            update(Profile)
            .where(Profile.user_id == referee_id, Profile.referral_rewarded_at.is_(None))
            .values(referral_rewarded_at=now)
        )
        if _changed(won) == 0:
            continue
        for person in (referee_id, referrer_id):
            await session.execute(
                update(Profile)
                .where(Profile.user_id == person)
                .values(credit_paise=Profile.credit_paise + s.referral_reward_paise)
            )
            session.add(
                CreditEntry(
                    user_id=person,
                    delta_paise=s.referral_reward_paise,
                    reason=CreditReason.referral_reward,
                    note="Referral",
                )  # fmt: skip
            )
            await send_notification(
                session, person, NotificationKind.credit_earned,
                {"amount": f"₹{s.referral_reward_paise // 100}"},
            )  # fmt: skip
        paid += 1
    await session.flush()
    return paid


async def wallet(session: AsyncSession, user_id: uuid.UUID) -> tuple[Profile, list[CreditEntry]]:
    profile = await session.get(Profile, user_id)
    assert profile is not None
    await ensure_referral_code(session, profile)
    entries = list(
        await session.scalars(
            select(CreditEntry)
            .where(CreditEntry.user_id == user_id)
            .order_by(CreditEntry.created_at.desc())
            .limit(30)
        )
    )
    return profile, entries
