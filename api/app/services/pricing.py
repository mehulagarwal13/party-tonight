import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.host_account import HostAccount
from app.models.profile import Profile
from app.services import settings


@dataclass(frozen=True)
class Quote:
    ticket_paise: int  # price x quantity, the host's price
    fee_paise: int  # platform fee, paid by the guest on top
    commission_paise: int  # taken from the host's share
    total_charge_paise: int  # what the guest pays
    host_net_paise: int  # what the host receives


def _bps(amount: int, bps: int) -> int:
    return (amount * bps + 5000) // 10000  # half-up, in integer paise


def commission_for(ticket_paise: int, commission_bps: int) -> int:
    return _bps(ticket_paise, commission_bps)


def host_net(ticket_paise: int, commission_bps: int) -> int:
    """What the host keeps of a ticket total after our commission (same rounding as `quote`)."""
    return ticket_paise - commission_for(ticket_paise, commission_bps)


def quote(price_paise: int, quantity: int, *, fee_bps: int, commission_bps: int) -> Quote:
    """All price rules live here, on the server. The web only shows what the API returns."""
    ticket = price_paise * quantity
    fee, commission = _bps(ticket, fee_bps), _bps(ticket, commission_bps)
    return Quote(ticket, fee, commission, ticket + fee, ticket - commission)


async def fees_for_host(session: AsyncSession, host_id: uuid.UUID) -> settings.FeeRates:
    """The rates a new booking with this host is priced at.

    The platform rates, except that a host with a launch offer pays the offer's commission
    until override_until (the moment it ends, the offer is over). The guest fee never changes.
    quote() stays pure: callers pass these rates into it and store the result on the booking.
    """
    rates = await settings.get_rates(session)
    commission = rates.host_commission_bps
    account = await session.get(HostAccount, host_id)
    if (
        account is not None
        and account.commission_bps_override is not None
        and account.override_until is not None
        and clock.utcnow() < account.override_until
    ):
        commission = account.commission_bps_override
    if await session.scalar(select(Profile.superhost_since).where(Profile.user_id == host_id)):
        # A Superhost pays the lower rate; a launch offer still wins if it is lower still.
        commission = min(commission, await settings.get_int(session, "superhost_commission_bps"))
    return settings.FeeRates(rates.guest_fee_bps, commission)
