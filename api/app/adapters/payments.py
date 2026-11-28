import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID, uuid4

from app.core.config import get_settings


@dataclass(frozen=True)
class GatewayOrder:
    order_id: str
    amount_paise: int


@dataclass(frozen=True)
class GatewayEvent:
    event_id: str  # unique per event; the idempotency key
    type: Literal["payment.captured", "payment.failed", "refund.processed"]
    order_id: str
    payment_id: str | None
    amount_paise: int


@dataclass(frozen=True)
class GatewayRefund:
    refund_id: str
    status: Literal["processed", "failed"]


class PaymentGateway(Protocol):
    """MockGateway (C5) implements this today; a real provider is one more file later."""

    async def create_order(self, *, booking_id: UUID, amount_paise: int) -> GatewayOrder: ...

    def verify_webhook(self, body: bytes, signature: str) -> bool: ...

    def parse_event(self, body: bytes) -> GatewayEvent: ...

    async def refund(
        self, *, payment_id: str, amount_paise: int, idempotency_key: str
    ) -> GatewayRefund: ...


class MockGateway:
    """Free stand-in for Razorpay. Orders, signed events and refunds all stay in-process."""

    def __init__(self, webhook_secret: str) -> None:
        self._secret = webhook_secret.encode()

    async def create_order(self, *, booking_id: UUID, amount_paise: int) -> GatewayOrder:
        return GatewayOrder(order_id=f"mock_order_{uuid4().hex}", amount_paise=amount_paise)

    def sign(self, body: bytes) -> str:
        return hmac.new(self._secret, body, hashlib.sha256).hexdigest()

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        return hmac.compare_digest(self.sign(body).encode(), signature.encode())

    def parse_event(self, body: bytes) -> GatewayEvent:
        data = json.loads(body)
        return GatewayEvent(
            event_id=data["event_id"],
            type=data["type"],
            order_id=data["order_id"],
            payment_id=data.get("payment_id"),
            amount_paise=int(data["amount_paise"]),
        )

    async def refund(
        self, *, payment_id: str, amount_paise: int, idempotency_key: str
    ) -> GatewayRefund:
        # Derived from the key, so the same key always yields the same refund.
        digest = hashlib.sha256(idempotency_key.encode()).hexdigest()[:24]
        return GatewayRefund(refund_id=f"mock_refund_{digest}", status="processed")


def get_gateway() -> PaymentGateway:
    """FastAPI dependency; tests override it with app.dependency_overrides."""
    return MockGateway(get_settings().payment_webhook_secret)
