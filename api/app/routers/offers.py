import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app.core import clock
from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.security import OptionalUser
from app.models.enums import PartyStatus
from app.models.party import Party, TicketTier
from app.schemas.offer import OfferCard, PartyOffer, TierOffer
from app.services import offers

router = APIRouter(tags=["offers"])


@router.get("/offers/active")
async def active_offers(session: DbSession) -> list[OfferCard]:
    """Offers running now with budget left, most important first. The web overlays them on cards:
    scope=parties lists party ids, hosts lists host ids, area gives the text to look for."""
    now = clock.utcnow()
    return await offers.cards(session, await offers.live_offers(session, now), now)


@router.get("/offers/for-party/{party_id}")
async def offer_for_party(
    party_id: uuid.UUID, viewer: OptionalUser, session: DbSession
) -> PartyOffer:
    """The best offer this viewer gets on each ticket of a party, and the price after it. Changes
    nothing; the booking itself decides again."""
    party = await session.get(Party, party_id)
    if party is None or party.status != PartyStatus.live:
        raise ApiError(404, "not_found", "Party not found.")
    now = clock.utcnow()
    tiers = (
        await session.scalars(
            select(TicketTier).where(TicketTier.party_id == party_id).order_by(TicketTier.position)
        )
    ).all()
    out: list[TierOffer] = []
    best: offers.Hit | None = None
    for t in tiers:
        hit = await offers.best_offer(
            session, viewer.id if viewer else None, party, t.price_paise, now
        )
        if hit is not None:
            out.append(TierOffer(tier_id=t.id, price_paise=t.price_paise, offer_paise=hit.paise,
                                 price_after_paise=t.price_paise - hit.paise))  # fmt: skip
            if best is None or hit.paise > best.paise:
                best = hit
    first = min(out, key=lambda t: t.price_paise, default=None)
    return PartyOffer(
        offer=(await offers.cards(session, [best.offer], now))[0] if best else None, tiers=out,
        price_paise=first.price_paise if first else None,
        price_after_paise=first.price_after_paise if first else None,
    )  # fmt: skip
