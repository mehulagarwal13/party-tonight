from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "dev"  # dev | staging | production
    # SQLite needs no install; the same code runs on Postgres by changing this URL.
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    supabase_url: str  # removed in C1 when our own auth replaces the Supabase JWT check
    jwt_secret: str = _DEV_SECRET
    access_ttl_min: int = 15
    refresh_ttl_days: int = 30
    uploads_dir: str = "./uploads"
    payment_webhook_secret: str = "dev-webhook-secret"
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
            self.jwt_secret == _DEV_SECRET or self.payment_webhook_secret == "dev-webhook-secret"
        ):
            raise ValueError("Set JWT_SECRET and PAYMENT_WEBHOOK_SECRET outside dev.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # supabase_url comes from the environment
