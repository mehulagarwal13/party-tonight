from dataclasses import dataclass


@dataclass(frozen=True)
class Quote:
    ticket_paise: int  # price x quantity, the host's price
    fee_paise: int  # platform fee, paid by the guest on top
    commission_paise: int  # taken from the host's share
    total_charge_paise: int  # what the guest pays
    host_net_paise: int  # what the host receives


def _bps(amount: int, bps: int) -> int:
    return (amount * bps + 5000) // 10000  # half-up, in integer paise


def quote(price_paise: int, quantity: int, *, fee_bps: int, commission_bps: int) -> Quote:
    """All price rules live here, on the server. The web only shows what the API returns."""
    ticket = price_paise * quantity
    fee, commission = _bps(ticket, fee_bps), _bps(ticket, commission_bps)
    return Quote(ticket, fee, commission, ticket + fee, ticket - commission)
