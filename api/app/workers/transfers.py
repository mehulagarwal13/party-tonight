import logging

from app.adapters.payouts import PayoutGatewayError, get_payout_gateway
from app.core.db import transaction
from app.services import ledger, payout_transfer

log = logging.getLogger("transfers")
_warned = False  # say it once, not every minute


async def run() -> None:
    """Send released payouts (auto mode), settle the ones in flight, and keep the ledger posted."""
    global _warned
    try:
        gateway = get_payout_gateway()
    except PayoutGatewayError as exc:  # e.g. the mock outside dev: send nothing, say why
        if not _warned:
            log.warning("payout transfers are off: %s", exc)
            _warned = True
    else:
        counts = await payout_transfer.transfer_due(gateway)
        if any(counts.values()):
            log.info("payout transfers: %s", counts)
    async with transaction() as session:
        await ledger.post_missing(session)


JOBS = [(60, run)]  # every minute; every step is idempotent
