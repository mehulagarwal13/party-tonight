from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-secret-change-me-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "dev"  # dev | staging | production
    # SQLite needs no install; the same code runs on Postgres by changing this URL.
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    jwt_secret: str = _DEV_SECRET
    access_ttl_min: int = 15
    refresh_ttl_days: int = 30
    guest_fee_bps: int = 500  # platform fee added on top of the ticket (5%)
    host_commission_bps: int = 500  # commission taken from the host's share (5%)
    uploads_dir: str = "./uploads"
    payment_webhook_secret: str = "dev-webhook-secret"
    # Booking and hosting need a verified identity and phone. Tests switch this off by default.
    enforce_trust_gates: bool = True
    # An admin may only approve an identity when an ID photo and a selfie were uploaded. Tests
    # switch this off by default.
    require_id_evidence: bool = True
    id_hash_secret: str = "dev-id-hash-secret"  # keys the one-way fingerprint of ID numbers
    run_jobs: bool = True  # in-process jobs; idempotent, so extra workers are safe
    otp_dev_code: str | None = None  # fixed OTP for local dev; ignored outside dev
    # localhost entries cover the Vite dev server and the Capacitor app shell.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "capacitor://localhost",
        "https://localhost",
    ]

    @model_validator(mode="after")
    def _no_dev_secrets_outside_dev(self) -> "Settings":
        if self.environment != "dev" and (
            self.jwt_secret == _DEV_SECRET
            or self.payment_webhook_secret == "dev-webhook-secret"
            or self.id_hash_secret == "dev-id-hash-secret"
        ):
            raise ValueError(
                "Set JWT_SECRET, PAYMENT_WEBHOOK_SECRET and ID_HASH_SECRET outside dev."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
