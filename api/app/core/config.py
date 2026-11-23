from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str  # Supabase transaction-pooler URL; required, set in api/.env
    supabase_url: str  # https://<ref>.supabase.co; JWKS and issuer are derived from it
    # localhost entries cover the Vite dev server and the Capacitor app shell.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "capacitor://localhost",
        "https://localhost",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # database_url comes from the environment
