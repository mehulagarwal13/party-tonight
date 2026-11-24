from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID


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
