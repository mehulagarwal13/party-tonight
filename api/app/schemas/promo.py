import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import CreditReason, PromoKind


class QuoteIn(BaseModel):
    tier_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=4)
    promo_code: str | None = Field(default=None, max_length=20)


class QuoteOut(BaseModel):
    list_paise: int  # the host's price for these seats
    promo_paise: int
    credit_paise: int  # paid from the wallet
    ticket_paise: int  # after discounts
    fee_paise: int
    total_paise: int  # what the guest pays
    code: str | None  # the code that was applied
    offer_paise: int = 0  # an automatic platform offer (never together with a code)
    offer_title: str | None = None
    offer_message: str | None = None  # "Offer applied: you save Rs X", ready to show
    original_total_paise: int = 0  # what this booking costs with no discount at all


class PromoIn(BaseModel):
    code: str = Field(min_length=4, max_length=20)
    kind: PromoKind
    value: int = Field(ge=1, le=10_000_000)
    max_uses: int | None = Field(default=None, ge=1, le=100_000)
    party_id: uuid.UUID | None = None
    first_booking_only: bool = False
    expires_at: datetime | None = None


class PromoPatch(BaseModel):
    active: bool


class PromoOut(BaseModel):
    id: uuid.UUID
    code: str
    kind: PromoKind
    value: int
    max_uses: int | None
    used: int
    party_id: uuid.UUID | None
    first_booking_only: bool
    expires_at: datetime | None
    active: bool
    platform_funded: bool


class CreditEntryOut(BaseModel):
    delta_paise: int
    reason: CreditReason
    note: str
    created_at: datetime


class WalletOut(BaseModel):
    balance_paise: int
    referral_code: str
    reward_paise: int  # what each person gets when an invited friend comes to a paid party
    invited: int  # people who signed up with my code
    rewarded: int  # of those, how many have already earned both of us a reward
    entries: list[CreditEntryOut]
