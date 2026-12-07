"""Phone alerts. A person subscribes from the app; important notifications are also pushed."""

import logging
import uuid
from datetime import timedelta
from typing import Any, cast
from urllib.parse import urlparse

from sqlalchemy import CursorResult, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.push import PushGone, get_push_sender, push_enabled
from app.core import clock
from app.core.db import transaction
from app.core.errors import ApiError
from app.models.enums import NotificationKind, PushStatus
from app.models.push import PushOutbox, PushSubscription
from app.services.mailer import notification_link

log = logging.getLogger("push")

MAX_DEVICES = 10
MAX_ATTEMPTS = 4
LEASE = timedelta(minutes=2)

# Alerts where minutes matter, or that a person is waiting for.
PUSH_KINDS = {
    NotificationKind.superhost_earned,
    NotificationKind.season_prize,
    NotificationKind.booking_confirmed,
    NotificationKind.request_approved,
    NotificationKind.request_rejected,
    NotificationKind.waitlist_offer,
    NotificationKind.booking_cancelled,
    NotificationKind.booking_request,
    NotificationKind.new_message,
    NotificationKind.party_reminder,
    NotificationKind.saved_filling,
    NotificationKind.payout_paid,
}


# The browsers' push services. The worker POSTs to the stored address, so never just any URL.
PUSH_SERVICES = (
    "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com", "push.apple.com",
)  # fmt: skip


async def subscribe(
    session: AsyncSession,
    user_id: uuid.UUID,
    endpoint: str,
    p256dh: str,
    auth: str,
    user_agent: str,
) -> None:
    """Remember a device. The same device signing in as someone else moves to that person."""
    url = urlparse(endpoint)
    host = url.hostname or ""
    known = any(host == s or host.endswith("." + s) for s in PUSH_SERVICES)
    if url.scheme != "https" or not known:
        raise ApiError(
            422, "validation_error", "Not a valid push address.", {"endpoint": "Invalid"}
        )
    existing = await session.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint)
    )
    if existing is not None:
        existing.user_id, existing.p256dh, existing.auth = user_id, p256dh, auth
        existing.user_agent = user_agent[:200]
        return
    mine = (
        await session.scalars(
            select(PushSubscription.id).where(PushSubscription.user_id == user_id)
        )
    ).all()
    if len(mine) >= MAX_DEVICES:
        raise ApiError(409, "too_many_devices", f"Alerts are on for {MAX_DEVICES} devices already.")
    session.add(
        PushSubscription(
            user_id=user_id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            user_agent=user_agent[:200],
        )
    )


async def unsubscribe(session: AsyncSession, user_id: uuid.UUID, endpoint: str) -> None:
    await session.execute(
        delete(PushSubscription).where(
            PushSubscription.user_id == user_id, PushSubscription.endpoint == endpoint
        )
    )


async def queue_push(
    session: AsyncSession, user_id: uuid.UUID, kind: NotificationKind, title: str, body: str,
    data: dict[str, Any],
) -> None:  # fmt: skip
    """Queue an alert, if push is on, the alert is worth it and the person has a device."""
    if not push_enabled() or kind not in PUSH_KINDS:
        return
    has_device = await session.scalar(
        select(PushSubscription.id).where(PushSubscription.user_id == user_id).limit(1)
    )
    if has_device is None:
        return
    session.add(
        PushOutbox(
            user_id=user_id,
            title=title[:120],
            body=body[:300],
            url=notification_link(kind, data),
            next_attempt_at=clock.utcnow(),
        )
    )
    await session.flush()


def _backoff(attempts: int) -> timedelta:
    return timedelta(minutes=2 ** min(attempts, 5))


async def deliver_due(limit: int = 50) -> dict[str, int]:
    """Send what is due, to every device of the person. No database transaction is open while
    talking to the network; each alert is claimed with a lease so two workers never double-send."""
    if not push_enabled():
        return {"sent": 0, "failed": 0}
    now = clock.utcnow()
    claimed: list[tuple[uuid.UUID, uuid.UUID, str, str, str]] = []
    async with transaction() as session:
        rows = (
            await session.scalars(
                select(PushOutbox)
                .where(PushOutbox.status == PushStatus.pending, PushOutbox.next_attempt_at <= now)
                .order_by(PushOutbox.next_attempt_at, PushOutbox.id)
                .limit(limit)
            )
        ).all()
        for row in rows:
            won = await session.execute(
                update(PushOutbox)
                .where(PushOutbox.id == row.id, PushOutbox.next_attempt_at == row.next_attempt_at)
                .values(next_attempt_at=now + LEASE)
            )
            if cast("CursorResult[Any]", won).rowcount:
                claimed.append((row.id, row.user_id, row.title, row.body, row.url))
    sender = get_push_sender()
    sent = failed = 0
    for outbox_id, user_id, title, body, url in claimed:
        async with transaction() as session:
            devices = (
                await session.scalars(
                    select(PushSubscription).where(PushSubscription.user_id == user_id)
                )
            ).all()
            targets = [
                (d.id, {"endpoint": d.endpoint, "keys": {"p256dh": d.p256dh, "auth": d.auth}})
                for d in devices
            ]
        reached = 0
        retry = False
        gone: list[uuid.UUID] = []
        for device_id, info in targets:
            try:
                await sender.send(info, {"title": title, "body": body, "url": url})
                reached += 1
            except PushGone:
                gone.append(device_id)  # the browser dropped it: forget the device
            except Exception as exc:  # noqa: BLE001
                retry = True
                log.warning("push to a device failed: %s", type(exc).__name__)
        async with transaction() as session:
            if gone:
                await session.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
            alert = await session.get(PushOutbox, outbox_id)
            assert alert is not None
            alert.attempts += 1
            if reached or not retry:  # delivered somewhere, or nowhere to deliver: done
                alert.status = PushStatus.sent
                sent += 1
            elif alert.attempts >= MAX_ATTEMPTS:
                alert.status = PushStatus.failed
                failed += 1
            else:
                alert.next_attempt_at = clock.utcnow() + _backoff(alert.attempts)
                failed += 1
    return {"sent": sent, "failed": failed}
