from app.core import clock
from app.core.db import transaction
from app.services.bookings import expire_due_holds


async def run() -> None:
    async with transaction() as session:
        await expire_due_holds(session, clock.utcnow())


JOBS = [(30, run)]  # every 30 seconds; releasing is idempotent
