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


def _mac_v(booking_id: uuid.UUID, version: int) -> str:
    return _mac(booking_id) if version == 0 else _mac_text(f"{booking_id}:v{version}")


def _mac_text(text: str) -> str:
    key = hashlib.sha256(b"ticket-key:" + get_settings().jwt_secret.encode()).digest()
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()[:32]


def make_ticket_token(booking_id: uuid.UUID, version: int = 0) -> str:
    """Version 0 is `id.mac`; after a transfer it is `id.version.mac`, so the old QR is dead."""
    if version == 0:
        return f"{booking_id}.{_mac(booking_id)}"
    return f"{booking_id}.{version}.{_mac_v(booking_id, version)}"


def parse_ticket(token: str) -> tuple[uuid.UUID, int] | None:
    """(booking id, ticket version) if the token is genuine, else None."""
    try:
        parts = token.strip().split(".")
        if len(parts) not in (2, 3):
            return None
        booking_id = uuid.UUID(parts[0])
        version = int(parts[1]) if len(parts) == 3 else 0
        mac = parts[-1]
        if version < 0 or (len(parts) == 3 and version == 0):
            return None
    except ValueError:
        return None
    return (booking_id, version) if hmac.compare_digest(mac, _mac_v(booking_id, version)) else None


def parse_ticket_token(token: str) -> uuid.UUID | None:
    """The booking id if the token is genuine, else None."""
    parsed = parse_ticket(token)
    return parsed[0] if parsed else None
