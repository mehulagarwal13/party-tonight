import uuid
from datetime import UTC, datetime, timedelta

from app.core.db import SessionLocal
from app.models.enums import AlcoholPolicy, CancellationPolicy, PartyStatus
from app.models.party import Party, PartyPhoto, PartyPrivate, TicketTier
from app.models.user import User

_n = 0


async def make_party(
    host: User,
    *,
    title: str | None = None,
    status: PartyStatus = PartyStatus.live,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    area: str = "Hauz Khas, South Delhi",
    vibes: list[str] | None = None,
    alcohol: AlcoholPolicy = AlcoholPolicy.none,
    capacity: int = 20,
    tiers: list[tuple[str, int, int, int]] | None = None,  # (name, price_paise, quantity, sold)
    photos: int = 1,
    address: str = "12 Secret Lane, Hauz Khas",
    slug: str | None = None,
    cancellation_policy: CancellationPolicy = CancellationPolicy.moderate,
    lat: float = 28.55,
    lng: float = 77.2,
    description: str = "A friendly little party.",
) -> Party:
    """Insert a party (default: live, tomorrow evening) directly, with tiers, photo rows and address."""
    global _n
    _n += 1
    start = start_at or datetime.now(UTC) + timedelta(days=1)
    async with SessionLocal() as s:
        party = Party(
            host_id=host.id,
            title=title or f"Party {_n}",
            slug=slug or f"party-{_n}-{uuid.uuid4().hex[:4]}",
            status=status,
            start_at=start,
            end_at=end_at or start + timedelta(hours=4),
            capacity=capacity,
            area_label=area,
            vibe_tags=vibes or [],
            alcohol_policy=alcohol,
            cancellation_policy=cancellation_policy,
            lat=lat,
            lng=lng,
            description=description,
        )
        s.add(party)
        await s.flush()
        s.add(PartyPrivate(party_id=party.id, full_address=address, address_notes="Ring bell 2"))
        for pos, (name, price, qty, sold) in enumerate(tiers or [("Regular", 50000, capacity, 0)]):
            s.add(
                TicketTier(
                    party_id=party.id,
                    name=name,
                    price_paise=price,
                    quantity=qty,
                    sold=sold,
                    position=pos,
                )
            )
        for pos in range(photos):
            s.add(
                PartyPhoto(party_id=party.id, path=f"parties/{party.id}/p{pos}.webp", position=pos)
            )
        await s.commit()
        return party
