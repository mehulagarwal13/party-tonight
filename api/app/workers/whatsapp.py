from app.core import clock
from app.core.db import transaction
from app.services import whatsapp


async def deliver() -> None:
    await whatsapp.deliver_due()


async def remind() -> None:
    async with transaction() as session:
        await whatsapp.remind_starting_soon(session, clock.utcnow())


JOBS = [(10, deliver), (300, remind)]  # both do nothing while WHATSAPP_BACKEND=off
