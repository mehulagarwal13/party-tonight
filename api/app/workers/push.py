from app.services.push import deliver_due


async def run() -> None:
    await deliver_due()


JOBS = [(5, run)]  # does nothing unless VAPID keys are set
