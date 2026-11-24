import uuid
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.models.party import Party, PartyPrivate


@dataclass(frozen=True)
class Address:
    full_address: str
    address_notes: str


async def address_for(
    session: AsyncSession, party_id: uuid.UUID, user_id: uuid.UUID
) -> Address | None:
    """The ONE place that decides who may see a party's exact address.

    Only the host, or a guest whose booking is confirmed or checked in. Everyone else gets None.
    Never read PartyPrivate anywhere else for a response.
    """
    party = await session.get(Party, party_id)
    if party is None:
        return None
    if party.host_id != user_id:
        has_booking = await session.scalar(
            select(
                exists().where(
                    Booking.party_id == party_id,
                    Booking.guest_id == user_id,
                    Booking.status.in_([BookingStatus.confirmed, BookingStatus.checked_in]),
                )
            )
        )
        if not has_booking:
            return None
    private = await session.get(PartyPrivate, party_id)
    return Address(private.full_address, private.address_notes) if private else None
