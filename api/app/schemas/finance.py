import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import PayoutStatus


class FinancePayout(BaseModel):
    id: uuid.UUID
    party_title: str
    host: str
    amount_paise: int
    tds_paise: int
    status: PayoutStatus
    released_at: datetime | None
    paid_at: datetime | None
    payment_reference: str | None
    attempts: int
    last_error: str | None
    next_attempt_at: datetime | None
    needs_approval: bool  # above the automatic ceiling and not yet approved


class StatusTotal(BaseModel):
    count: int
    paise: int


class Reconcile(BaseModel):
    ok: bool
    difference_paise: int  # 0 when every rupee is accounted for
    expected_held_paise: int  # what the payments, refunds and payouts say we hold for hosts
    ledger_held_paise: int  # what the ledger says


class FinanceSummary(BaseModel):
    collected_paise: int  # everything guests paid into the platform account
    refunded_paise: int
    chargebacks_paise: int  # taken back by a guest's bank
    escrow_paise: int  # held for hosts: the party has not been released yet
    owed_to_hosts_paise: int  # released, not yet sent
    paid_out_paise: int  # sent to hosts
    revenue_paise: int  # our fees and commission (recognised when a payout is released)
    withheld_paise: int  # section 194-O tax kept back, to be paid to the government
    promo_funded_paise: int  # discounts we fund, added to what hosts are owed
    reconcile: Reconcile
    payout_mode: str
    auto_payout_max_paise: int
    tds_bps: int
    payouts_by_status: dict[str, StatusTotal]
    failed: list[FinancePayout]
    awaiting_approval: list[FinancePayout]
