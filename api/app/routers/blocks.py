import uuid

from fastapi import APIRouter

from app.core.db import DbSession
from app.core.security import AuthUser
from app.schemas.blocks import BlockedPerson
from app.services import blocks

router = APIRouter(prefix="/me/blocks", tags=["blocks"])


@router.get("")
async def mine(user: AuthUser, session: DbSession) -> list[BlockedPerson]:
    return await blocks.my_blocks(session, user.id)


@router.put("/{username}", status_code=204)
async def block(username: str, user: AuthUser, session: DbSession) -> None:
    await blocks.block_user(session, user.id, await blocks.user_id_for(session, username))


@router.delete("/{username}", status_code=204)
async def unblock(username: str, user: AuthUser, session: DbSession) -> None:
    await blocks.unblock_user(session, user.id, await blocks.user_id_for(session, username))


@router.put("/by-booking/{booking_id}", status_code=204)
async def block_my_guest(booking_id: uuid.UUID, user: AuthUser, session: DbSession) -> None:
    """A host blocks the person behind one of their bookings (from the guest list)."""
    await blocks.block_user(
        session, user.id, await blocks.guest_of_booking(session, user.id, booking_id)
    )
