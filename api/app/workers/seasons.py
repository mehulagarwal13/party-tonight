from app.core import clock
from app.core.db import transaction
from app.services import seasons


async def run() -> None:
    async with transaction() as session:
        await seasons.award_last_month(session, clock.utcnow())


JOBS = [(3600, run)]  # pays last month's city winners once, soon after the month ends
