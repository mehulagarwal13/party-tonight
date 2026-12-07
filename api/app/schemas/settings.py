from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.settings import MAX_AUTO_PAYOUT_PAISE, MAX_BPS, MAX_TDS_BPS


class SettingsOut(BaseModel):
    guest_fee_bps: int
    host_commission_bps: int
    payout_mode: Literal["auto", "manual"] = "manual"
    auto_payout_max_paise: int = 0
    tds_bps: int = 0
    superhost_commission_bps: int = 300


class SettingsPatch(BaseModel):
    """Only the fields sent are changed. Unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")
    guest_fee_bps: int | None = Field(default=None, ge=0, le=MAX_BPS)
    host_commission_bps: int | None = Field(default=None, ge=0, le=MAX_BPS)
    payout_mode: Literal["auto", "manual"] | None = None
    auto_payout_max_paise: int | None = Field(default=None, ge=0, le=MAX_AUTO_PAYOUT_PAISE)
    tds_bps: int | None = Field(default=None, ge=0, le=MAX_TDS_BPS)
    superhost_commission_bps: int | None = Field(default=None, ge=0, le=MAX_BPS)
