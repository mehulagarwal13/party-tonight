from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-secret-change-me-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Fails closed: a server that forgets to set ENVIRONMENT is treated as production.
    environment: str = "production"  # dev | staging | production
    # SQLite needs no install; the same code runs on Postgres by changing this URL.
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    jwt_secret: str = _DEV_SECRET
    access_ttl_min: int = 15
    refresh_ttl_days: int = 30
    guest_fee_bps: int = 500  # platform fee added on top of the ticket (5%)
    host_commission_bps: int = 500  # commission taken from the host's share (5%)
    superhost_commission_bps: int = 300  # a Superhost's commission instead (3%)
    uploads_dir: str = "./uploads"
    # Email: set SMTP_HOST (any SMTP service, e.g. Brevo's free tier) to send real mail.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_tls: bool = True  # STARTTLS on port 587; set False only for a local test server
    email_from: str = "Project Party <no-reply@localhost>"
    # Web push (phone alerts): generate keys with `python -m app.scripts.vapid`. Off when unset.
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str = "mailto:support@example.com"
    # WhatsApp alerts (ticket, "starts soon", a waitlist seat) through Meta's WhatsApp Cloud API.
    # off | fake (dev: logged, never sent) | meta. See docs/WHATSAPP.md for the message templates.
    whatsapp_backend: str = "off"
    whatsapp_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_language: str = "en"  # the language code the templates were approved in
    web_base_url: str = "http://localhost:5173"  # used in links we email
    payment_webhook_secret: str = "dev-webhook-secret"  # also the Razorpay webhook secret
    payment_provider: str = "mock"  # mock | razorpay
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    # Paying hosts: "mock" (dev), "razorpayx" (RazorpayX Payouts) or "route" (Razorpay Route: the
    # gateway holds the money). See adapters/payouts.py and docs/MONEY-FLOW.md. The three values
    # below are only defaults: an admin changes them in Settings.
    payout_provider: str = "mock"
    razorpayx_account_number: str | None = None  # the RazorpayX account payouts leave from
    payout_mode: str = "manual"  # manual: an admin pays by hand | auto: the worker sends payouts
    auto_payout_max_paise: int = 2_000_000  # a bigger payout needs an admin's OK (Rs 20,000)
    tds_bps: int = 0  # section 194-O tax withheld from each payout, in basis points (100 = 1%)
    # Booking and hosting need a verified face and phone. Tests switch this off by default.
    enforce_trust_gates: bool = True
    # Booking and listing need signed e-consents (services/consent.py). Tests switch this off.
    enforce_consent: bool = True
    # People are verified by a live face check against their profile photo: no ID number is ever
    # collected. Booking and hosting also need a confirmed email address (sent through SMTP).
    require_email_verification: bool = True
    # The face engine: "opencv" (real; needs the model files, see scripts/get_face_models.py),
    # "fake" (dev and tests only: accepts any photo) or "off" (every check goes to an admin).
    face_backend: str = "opencv"
    face_models_dir: str = str(Path(__file__).resolve().parents[2] / "models" / "face")
    face_pass: float = 0.45  # similarity at or above this to the profile photo verifies at once
    face_review: float = 0.28  # between this and face_pass, an admin looks (below it: try again)
    face_duplicate: float = 0.55  # a face this close to another account's goes to an admin
    # Referral: both get this credit after the invited one attends a paid party (0 turns it off).
    referral_reward_paise: int = 10000
    referral_min_ticket_paise: int = 20000  # the invited person's ticket must be at least this
    referral_max_rewards: int = 10  # per inviter, so a farm of accounts cannot drain credit
    # Shown on receipts. Leave the tax number empty until the business is registered for GST.
    invoice_legal_name: str = "Project Party"
    invoice_gstin: str | None = None
    support_email: str = "support@example.com"
    # City whose courts (and arbitration seat) the signed agreements name. A lawyer picks it.
    legal_city: str | None = None
    # Optional error reports to Sentry (the free plan) or a self-hosted GlitchTip. Off unless set.
    # Needs `pip install sentry-sdk` on the server. No personal data is ever sent.
    sentry_dsn: str | None = None
    sentry_traces_rate: float = 0.0  # share of requests to time; 0 keeps it free and quiet
    log_level: str = "INFO"
    run_jobs: bool = True  # in-process jobs; idempotent, so extra workers are safe
    otp_dev_code: str | None = None  # fixed OTP for local dev; ignored outside dev
    # localhost entries cover the Vite dev server and the Capacitor app shell.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "capacitor://localhost",
        "https://localhost",
    ]

    @model_validator(mode="after")
    def _safe_outside_dev(self) -> "Settings":
        if self.environment == "dev":
            return self
        secrets = (self.jwt_secret, self.payment_webhook_secret)
        if self.jwt_secret == _DEV_SECRET or self.payment_webhook_secret == "dev-webhook-secret":
            raise ValueError("Set JWT_SECRET and PAYMENT_WEBHOOK_SECRET outside dev.")
        if any(len(v) < 32 for v in secrets):
            raise ValueError("JWT_SECRET and PAYMENT_WEBHOOK_SECRET need 32+ characters.")
        if not self.enforce_trust_gates:
            raise ValueError("Trust gates cannot be switched off outside dev.")
        if not self.enforce_consent:
            raise ValueError("Consent checks cannot be switched off outside dev.")
        if self.face_backend not in ("opencv", "off"):
            raise ValueError("FACE_BACKEND must be opencv (or off) outside dev.")
        if self.payment_provider != "razorpay":
            raise ValueError(
                "Set PAYMENT_PROVIDER=razorpay outside dev (the test gateway is dev only)."
            )
        if not (self.razorpay_key_id and self.razorpay_key_secret):
            raise ValueError("Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.")
        if "localhost" in self.web_base_url:
            raise ValueError("Set WEB_BASE_URL to the public web address outside dev.")
        if self.payout_provider not in ("mock", "razorpayx", "route"):
            raise ValueError("PAYOUT_PROVIDER must be mock, razorpayx or route.")
        if self.payout_mode == "auto" and self.payout_provider == "mock":
            raise ValueError("Automatic payouts need PAYOUT_PROVIDER=razorpayx or route.")
        if self.payout_provider == "razorpayx" and not self.razorpayx_account_number:
            raise ValueError("Set RAZORPAYX_ACCOUNT_NUMBER for RazorpayX payouts.")
        if self.otp_dev_code:
            raise ValueError("OTP_DEV_CODE is for local development only.")
        if self.whatsapp_backend not in ("off", "meta"):
            raise ValueError("WHATSAPP_BACKEND must be meta (or off) outside dev.")
        if self.whatsapp_backend == "meta" and not (
            self.whatsapp_token and self.whatsapp_phone_number_id
        ):
            raise ValueError("Set WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID for WhatsApp.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
