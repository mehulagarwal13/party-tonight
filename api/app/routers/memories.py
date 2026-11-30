import uuid
from typing import Annotated

from fastapi import APIRouter, Form, UploadFile

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser, OptionalUser
from app.models.enums import Role
from app.schemas.memories import MemoryOut
from app.services import memories
from app.services.images import MAX_UPLOAD_BYTES

router = APIRouter(tags=["memories"])
_posts = RateLimiter(limit=20, window=3600)


@router.get("/parties/{party_id}/memories")
async def list_memories(
    party_id: uuid.UUID, session: DbSession, viewer: OptionalUser
) -> list[MemoryOut]:
    """Photos from a finished party (anyone can look)."""
    return await memories.for_party(session, party_id, viewer.id if viewer else None)


@router.post("/parties/{party_id}/memories", status_code=201)
async def add_memory(
    party_id: uuid.UUID,
    file: UploadFile,
    user: AuthUser,
    session: DbSession,
    caption: Annotated[str, Form(max_length=200)] = "",
) -> MemoryOut:
    _posts.hit(str(user.id))
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    return await memories.post(session, user.id, party_id, data, caption)


@router.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(memory_id: uuid.UUID, user: AuthUser, session: DbSession) -> None:
    await memories.remove(session, user.id, user.role == Role.admin, memory_id)
