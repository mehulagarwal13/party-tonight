from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

NotificationKind = Literal[
    "booking_confirmed",
    "booking_request",
    "booking_cancelled",
    "party_reminder",
    "rating_request",
]


async def send_notification(
    session: AsyncSession, user_id: UUID, kind: NotificationKind, data: dict[str, Any]
) -> None:
    """Queue a message for a user (email/SMS/WhatsApp chosen by the worker).

    Real version inserts a `notifications` row in the caller's transaction, so nothing is
    sent if the caller rolls back. STUB (C21 makes it real): today it does nothing.
    """
