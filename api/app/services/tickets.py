"""QR ticket tokens. Nothing is stored: the token is the booking id plus an HMAC of it, so it
can be shown again any time and cannot be forged or guessed. Reuse is blocked at check-in by an
atomic status change, not by the token."""

import hashlib
import hmac
import uuid

from app.core.config import get_settings


def _mac(booking_id: uuid.UUID) -> str:
    key = hashlib.sha256(b"ticket-key:" + get_settings().jwt_secret.encode()).digest()
    return hmac.new(key, str(booking_id).encode(), hashlib.sha256).hexdigest()[:32]


def make_ticket_token(booking_id: uuid.UUID) -> str:
    return f"{booking_id}.{_mac(booking_id)}"


def parse_ticket_token(token: str) -> uuid.UUID | None:
    """The booking id if the token is genuine, else None."""
    try:
        raw_id, mac = token.strip().split(".", 1)
        booking_id = uuid.UUID(raw_id)
    except ValueError:
        return None
    return booking_id if hmac.compare_digest(mac, _mac(booking_id)) else None
