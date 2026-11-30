"""Pay referral rewards once the invited person has really come to a finished party."""

from app.core import clock
from app.core.db import transaction
from app.services.promotions import reward_referrals


async def pay_referrals() -> None:
    async with transaction() as session:
        await reward_referrals(session, clock.utcnow())


JOBS = [(600.0, pay_referrals)]
