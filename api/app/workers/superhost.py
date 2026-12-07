from app.core import clock
from app.core.db import transaction
from app.services import superhost


async def run() -> None:
    async with transaction() as session:
        await superhost.check_all(session, clock.utcnow())


JOBS = [(3600, run)]  # gives and takes the Superhost status, and tells the host
