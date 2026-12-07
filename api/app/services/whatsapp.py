"""WhatsApp alerts: the ticket, "your party starts soon" and a waitlist seat. Only to people who
switched them on and have a verified phone number. Queued in the same transaction as the event,
sent by a worker (workers/whatsapp.py) with retries; each message goes once (the outbox key)."""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.whatsapp import WhatsAppError, get_whatsapp_sender, whatsapp_enabled
from app.core import clock
from app.core.db import transaction
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, PushStatus
from app.models.party import Party
from app.models.user import User
from app.models.whatsapp import WhatsAppOutbox
from app.services.mailer import link, notification_link
from app.services.point_ledger import IST

log = logging.getLogger("whatsapp")

# The templates to create and get approved in WhatsApp Manager (docs/WHATSAPP.md has the text).
TICKET = "pp_ticket"  # {{1}} party, {{2}} ticket link
STARTS_SOON = "pp_starts_soon"  # {{1}} party, {{2}} start time, {{3}} ticket link
WAITLIST_SEAT = "pp_waitlist_seat"  # {{1}} party, {{2}} link to pay
FOR_KIND = {
    NotificationKind.booking_confirmed: TICKET,
    NotificationKind.waitlist_offer: WAITLIST_SEAT,
}
SOON = timedelta(hours=2)
MAX_ATTEMPTS = 5
LEASE = timedelta(minutes=5)


async def _reachable(session: AsyncSession, user_id: uuid.UUID) -> bool:
    user = await session.get(User, user_id)
    return bool(user and user.whatsapp_alerts and user.phone and user.phone_verified_at)


async def queue(
    session: AsyncSession, user_id: uuid.UUID, template: str, params: list[str],
    ref_id: uuid.UUID | None,
) -> bool:  # fmt: skip
    """Queue one message, if WhatsApp is on and the person wants it. Once per (template, ref)."""
    if not whatsapp_enabled() or not await _reachable(session, user_id):
        return False
    row = WhatsAppOutbox(
        user_id=user_id, template=template, params=[p[:200] for p in params], ref_id=ref_id,
        next_attempt_at=clock.utcnow(),
    )  # fmt: skip
    try:
        async with session.begin_nested():
            session.add(row)
    except IntegrityError:
        return False
    return True


async def for_notification(
    session: AsyncSession, user_id: uuid.UUID, kind: NotificationKind, data: dict[str, Any]
) -> None:
    template = FOR_KIND.get(kind)
    if template is None or not isinstance(data.get("booking_id"), str):
        return
    try:
        ref = uuid.UUID(data["booking_id"])
    except ValueError:
        return
    title = str(data.get("title") or "your party")
    await queue(session, user_id, template, [title, notification_link(kind, data)], ref)


async def remind_starting_soon(session: AsyncSession, now: datetime) -> int:
    """For confirmed guests of parties starting within two hours. Safe to run every few minutes."""
    if not whatsapp_enabled():
        return 0
    rows = (
        await session.execute(
            select(Booking.id, Booking.guest_id, Party.title, Party.start_at)
            .join(Party, Party.id == Booking.party_id)
            .join(User, User.id == Booking.guest_id)
            .where(
                Party.status == PartyStatus.live,
                Party.start_at > now,
                Party.start_at <= now + SOON,
                Booking.status == BookingStatus.confirmed,
                User.whatsapp_alerts.is_(True),
            )
        )
    ).all()
    queued = 0
    for booking_id, guest_id, title, start_at in rows:
        at = start_at.astimezone(IST).strftime("%-I:%M %p") if start_at else "soon"
        queued += await queue(
            session, guest_id, STARTS_SOON, [title, at, link(f"/tickets/{booking_id}")], booking_id
        )
    return queued


async def set_alerts(session: AsyncSession, user_id: uuid.UUID, enabled: bool) -> None:
    user = await session.get(User, user_id)
    assert user is not None
    if enabled and not (user.phone and user.phone_verified_at):
        raise ApiError(
            409, "phone_not_verified", "Confirm your phone number first, then switch this on."
        )
    user.whatsapp_alerts = enabled


async def deliver_due(limit: int = 50) -> dict[str, int]:
    """Send what is due. Each message is claimed with a lease, so two workers never double-send,
    and no transaction is open while talking to WhatsApp."""
    if not whatsapp_enabled():
        return {"sent": 0, "failed": 0}
    now = clock.utcnow()
    claimed: list[tuple[uuid.UUID, uuid.UUID, str, list[str]]] = []
    async with transaction() as session:
        rows = (
            await session.scalars(
                select(WhatsAppOutbox)
                .where(
                    WhatsAppOutbox.status == PushStatus.pending,
                    WhatsAppOutbox.next_attempt_at <= now,
                )
                .order_by(WhatsAppOutbox.next_attempt_at, WhatsAppOutbox.id)
                .limit(limit)
            )
        ).all()
        for row in rows:
            won = await session.execute(
                update(WhatsAppOutbox)
                .where(
                    WhatsAppOutbox.id == row.id,
                    WhatsAppOutbox.next_attempt_at == row.next_attempt_at,
                )
                .values(next_attempt_at=now + LEASE)
            )
            if won.rowcount:  # type: ignore[attr-defined]
                claimed.append((row.id, row.user_id, row.template, list(row.params)))
    sender = get_whatsapp_sender()
    sent = failed = 0
    for outbox_id, user_id, template, params in claimed:
        async with transaction() as session:
            user = await session.get(User, user_id)  # read now: they may have switched it off
            to = user.phone if user and user.whatsapp_alerts and user.phone_verified_at else None
        error: WhatsAppError | None = None
        if to:
            try:
                await sender.send(to, template, params)
            except WhatsAppError as exc:
                error = exc
                log.warning("whatsapp %s failed: %s", template, exc)
        async with transaction() as session:
            msg = await session.get(WhatsAppOutbox, outbox_id)
            assert msg is not None
            msg.attempts += 1
            if error is None:  # sent, or nobody to send to any more: done either way
                msg.status = PushStatus.sent
                sent += 1
                continue
            failed += 1
            msg.last_error = str(error)[:200]
            if error.retry and msg.attempts < MAX_ATTEMPTS:
                msg.next_attempt_at = clock.utcnow() + timedelta(minutes=2**msg.attempts)
            else:
                msg.status = PushStatus.failed
    return {"sent": sent, "failed": failed}
