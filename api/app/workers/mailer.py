from app.core.config import get_settings
from app.services.mailer import deliver_due


async def run() -> None:
    await deliver_due()


# Quick in dev so emails show up in the log within seconds; every 20 s otherwise.
JOBS = [(3 if get_settings().environment == "dev" else 20, run)]
