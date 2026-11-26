from app.core import clock
from app.core.db import transaction
from app.services.payouts import release_due_payouts


async def run() -> None:
    async with transaction() as session:
        await release_due_payouts(session, clock.utcnow())


JOBS = [(300, run)]  # every five minutes; releasing is idempotent
