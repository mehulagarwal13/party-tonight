"""In-app notifications. OWNER: platform dev (dev-a), S12.

`send_notification` writes the row inside the caller's transaction, so a message exists only if the
thing it announces really happened (a rolled-back cancellation sends nothing).
"""

import uuid
from typing import Any

from sqlalchemy import ColumnElement, exists
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import NotificationKind as K
from app.models.notification import Notification
from app.services import whatsapp
from app.services.mailer import email_notification
from app.services.push import queue_push

# kind -> (title, body). Placeholders come from the data dict; a missing one renders as nothing.
TEMPLATES: dict[K, tuple[str, str]] = {
    K.booking_confirmed: (
        "You're in!",
        "Your booking for {title} is confirmed. The address and your ticket are in My tickets.",
    ),
    K.booking_request: ("New request to join", "{name} asked to join {title}."),
    K.request_approved: (
        "Request approved",
        "The host approved your request for {title}. Pay within 2 hours to keep your seat.",
    ),
    K.request_rejected: ("Request declined", "The host could not take your request for {title}."),
    K.booking_cancelled: (
        "Booking cancelled",
        "{title} was cancelled. {reason} Any refund due is on its way.",
    ),
    K.party_reminder: (
        "Tomorrow: {title}",
        "{title} starts soon. Your ticket and the address are in My tickets.",
    ),
    K.rating_request: ("How was {title}?", "Tell us how it went and rate the people you met."),
    K.listing_approved: ("Your party is live", "{title} was approved and is now live."),
    K.listing_rejected: ("Your listing needs changes", "{title}: {reason}"),
    K.saved_filling: (
        "Filling up: {title}",
        "Only {left} seats left for a party you saved. Book before it is gone.",
    ),
    K.credit_earned: (
        "You earned {amount} credit",
        "Thanks for bringing a friend. The credit is in your wallet for your next booking.",
    ),
    K.new_announcement: ("Update for {title}", "A message from the host: {text}"),
    K.followed_host_party: (
        "{name} has a new party",
        "{title} is now live. Seats go quickly, so take a look.",
    ),
    K.ticket_transferred: (
        "A ticket was sent to you",
        "{name} sent you a ticket for {title}. It is in My tickets.",
    ),
    K.support_reply: ("Support replied", "We answered your message: {subject}"),
    K.season_prize: (
        "You won {amount} in the {city} season",
        "You finished #{rank} in {city} for {month}. The credit is in your wallet.",
    ),
    K.superhost_earned: (
        "You are a Superhost",
        "Your parties fill up, rate well and go ahead. Enjoy the badge, a spot in "
        "Superhost picks and a lower commission.",
    ),
    K.superhost_lost: (
        "Your Superhost status has paused",
        "One of the Superhost targets slipped. Open Host to see which, and get it back.",
    ),
    K.co_host_invited: (
        "You are invited to co-host",
        "{name} asked you to help run {title}. Open Host to accept.",
    ),
    K.new_message: (
        "New message from {name}",
        "About {title}. Open Project Party to read and reply.",
    ),
    K.payout_paid: (
        "Payout sent",
        "{amount} for {title} was sent to your UPI id. Bank reference: {reference}.",
    ),
    K.waitlist_offer: (
        "A seat opened up",
        "A seat opened up for {title}. Pay within 30 minutes to keep it.",
    ),
}


class _Blank(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return ""


def render(kind: K, data: dict[str, Any]) -> tuple[str, str]:
    title, body = TEMPLATES[kind]
    values = _Blank({k: str(v) for k, v in data.items()})
    return title.format_map(values).strip()[:120], " ".join(body.format_map(values).split())[:500]


def not_sent(kind: K, user_id: Any, ref_id: Any) -> ColumnElement[bool]:
    """A WHERE clause for jobs: leave out people who already have this message. Without it a job
    retries every old send each run, and each retry is a failed insert inside its transaction."""
    return ~exists().where(
        Notification.user_id == user_id, Notification.kind == kind, Notification.ref_id == ref_id
    )


async def send_notification(
    session: AsyncSession,
    user_id: uuid.UUID,
    kind: K,
    data: dict[str, Any],
    ref_id: uuid.UUID | None = None,
) -> bool:
    """Queue a message. With `ref_id`, the same person gets the same kind about the same thing
    only once (a second call quietly does nothing and returns False)."""
    title, body = render(kind, data)
    note = Notification(
        user_id=user_id, kind=kind, title=title, body=body, data=data, ref_id=ref_id
    )
    try:
        async with session.begin_nested():  # a duplicate undoes only this insert
            session.add(note)
    except IntegrityError:
        return False
    await session.flush()
    await email_notification(session, user_id, kind, title, body, data)
    await queue_push(session, user_id, kind, title, body, data)
    await whatsapp.for_notification(session, user_id, kind, data)
    return True
