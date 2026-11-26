from pydantic import BaseModel, ConfigDict, Field

from app.services.settings import MAX_BPS


class SettingsOut(BaseModel):
    guest_fee_bps: int
    host_commission_bps: int


class SettingsPatch(BaseModel):
    """Only the fields sent are changed. Unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")
    guest_fee_bps: int | None = Field(default=None, ge=0, le=MAX_BPS)
    host_commission_bps: int | None = Field(default=None, ge=0, le=MAX_BPS)
