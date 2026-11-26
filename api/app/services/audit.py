import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog


async def write_audit(
    session: AsyncSession,
    actor_id: uuid.UUID,
    action: str,
    target_type: str,
    target_id: object,
    data: dict[str, Any] | None = None,
) -> None:
    """Record an admin action in the caller's transaction, so it exists only if the action does."""
    session.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            data=data,
        )
    )
    await session.flush()
