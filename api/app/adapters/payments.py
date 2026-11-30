import hashlib
import hmac
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

import httpx

from app.core.config import get_settings
from app.core.errors import ApiError

log = logging.getLogger("payments")


@dataclass(frozen=True)
class GatewayOrder:
    order_id: str
    amount_paise: int


@dataclass(frozen=True)
class GatewayEvent:
    event_id: str  # unique per event; the idempotency key
    type: Literal[
        "payment.captured",
        "payment.failed",
        "refund.processed",
        "dispute.open",
        "dispute.won",
        "dispute.lost",
        "dispute.closed",
    ]
    order_id: str
    payment_id: str | None
    amount_paise: int
    dispute_id: str | None = None  # chargebacks only
    reason: str | None = None
    respond_by: datetime | None = None


@dataclass(frozen=True)
class GatewayRefund:
    refund_id: str
    status: Literal["processed", "failed"]


class PaymentGateway(Protocol):
    """MockGateway (C5) implements this today; a real provider is one more file later."""

    async def create_order(self, *, booking_id: UUID, amount_paise: int) -> GatewayOrder: ...

    def verify_webhook(self, body: bytes, signature: str) -> bool: ...

    def parse_event(self, body: bytes, event_id: str | None = None) -> GatewayEvent | None:
        """None for an event we do not act on (the route then answers 200 and ignores it)."""
        ...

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

    def parse_event(self, body: bytes, event_id: str | None = None) -> GatewayEvent | None:
        data = json.loads(body)
        return GatewayEvent(
            event_id=data["event_id"],
            type=data["type"],
            order_id=data.get("order_id", ""),
            payment_id=data.get("payment_id"),
            amount_paise=int(data["amount_paise"]),
            dispute_id=data.get("dispute_id"),
            reason=data.get("reason"),
            respond_by=datetime.fromisoformat(data["respond_by"])
            if data.get("respond_by")
            else None,
        )

    async def refund(
        self, *, payment_id: str, amount_paise: int, idempotency_key: str
    ) -> GatewayRefund:
        # Derived from the key, so the same key always yields the same refund.
        digest = hashlib.sha256(idempotency_key.encode()).hexdigest()[:24]
        return GatewayRefund(refund_id=f"mock_refund_{digest}", status="processed")


class RazorpayGateway:
    """Razorpay (https://razorpay.com/docs/api): orders, signed webhooks and refunds.

    Money is confirmed only by the signed `payment.captured` webhook, exactly like the mock. The
    signature is HMAC-SHA256 of the raw body with the webhook secret, the same scheme as the mock.
    Written against the public API docs and tested with a fake HTTP server; try it with Razorpay's
    test keys before going live."""

    API = "https://api.razorpay.com/v1"

    def __init__(
        self,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._auth = (key_id, key_secret)
        self._secret = webhook_secret.encode()
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(auth=self._auth, timeout=15, transport=self._transport)

    async def _call(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        try:
            async with self._client() as client:
                response = await client.request(method, f"{self.API}{path}", **kw)
        except httpx.HTTPError as exc:
            log.warning("razorpay %s %s failed: %s", method, path, type(exc).__name__)
            raise ApiError(
                502, "payment_unavailable", "Payments are busy. Please try again."
            ) from exc
        if response.status_code >= 400:
            log.warning("razorpay %s %s -> %s", method, path, response.status_code)
            raise ApiError(502, "payment_unavailable", "Payments are busy. Please try again.")
        return response.json()  # type: ignore[no-any-return]

    async def create_order(self, *, booking_id: UUID, amount_paise: int) -> GatewayOrder:
        data = await self._call(
            "POST",
            "/orders",
            json={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": str(booking_id)[:40],
                "notes": {"booking_id": str(booking_id)},
            },
        )
        return GatewayOrder(order_id=data["id"], amount_paise=int(data["amount"]))

    def verify_webhook(self, body: bytes, signature: str) -> bool:
        expected = hmac.new(self._secret, body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected.encode(), signature.encode())

    def parse_event(self, body: bytes, event_id: str | None = None) -> GatewayEvent | None:
        data = json.loads(body)
        name = data.get("event", "")
        if name.startswith("payment.dispute."):
            return self._parse_dispute(data, name, event_id)
        kind = {"payment.captured": "payment.captured", "payment.failed": "payment.failed"}.get(
            name
        )
        if kind is None:  # order.paid, refund events, settlements...: nothing for us to do
            return None
        entity = data["payload"]["payment"]["entity"]
        # Razorpay sends a unique id in the X-Razorpay-Event-Id header. A retry carries the same
        # body, so the fallback (event + payment + time) is stable across retries too.
        return GatewayEvent(
            event_id=event_id or f"rzp:{kind}:{entity['id']}:{data.get('created_at', '')}",
            type=kind,  # type: ignore[arg-type]
            order_id=entity["order_id"],
            payment_id=entity["id"],
            amount_paise=int(entity["amount"]),
        )

    @staticmethod
    def _parse_dispute(
        data: dict[str, Any], name: str, event_id: str | None
    ) -> GatewayEvent | None:
        """payment.dispute.created / under_review / action_required keep it open; won, lost and
        closed end it. Anything else is ignored."""
        kind = {
            "created": "dispute.open", "under_review": "dispute.open",
            "action_required": "dispute.open", "won": "dispute.won",
            "lost": "dispute.lost", "closed": "dispute.closed",
        }.get(name.removeprefix("payment.dispute."))  # fmt: skip
        if kind is None:
            return None
        d = data["payload"]["dispute"]["entity"]
        due = d.get("respond_by")
        return GatewayEvent(
            event_id=event_id or f"rzp:{name}:{d['id']}:{data.get('created_at', '')}",
            type=kind,  # type: ignore[arg-type]
            order_id="",
            payment_id=d["payment_id"],
            amount_paise=int(d.get("amount", 0)),
            dispute_id=d["id"],
            reason=d.get("reason_code") or d.get("reason_description"),
            respond_by=datetime.fromtimestamp(int(due), UTC) if due else None,
        )

    async def refund(
        self, *, payment_id: str, amount_paise: int, idempotency_key: str
    ) -> GatewayRefund:
        # Razorpay has no idempotency header for refunds, so ours is the receipt: look for a refund
        # we already made with it (a crash after the call, before we saved it) before making one.
        receipt = hashlib.sha256(idempotency_key.encode()).hexdigest()[:40]
        listed = await self._call("GET", f"/payments/{payment_id}/refunds", params={"count": 100})
        for item in listed.get("items", []):
            if item.get("receipt") == receipt:
                return self._refund_result(item)
        made = await self._call(
            "POST",
            f"/payments/{payment_id}/refund",
            json={"amount": amount_paise, "speed": "normal", "receipt": receipt},
        )
        return self._refund_result(made)

    @staticmethod
    def _refund_result(item: dict[str, Any]) -> GatewayRefund:
        # "pending" is normal: the bank settles a refund over a few days, but it is accepted.
        ok = item.get("status") in ("processed", "pending")
        return GatewayRefund(refund_id=item["id"], status="processed" if ok else "failed")


def get_gateway() -> PaymentGateway:
    """FastAPI dependency; tests override it with app.dependency_overrides."""
    s = get_settings()
    if s.payment_provider == "razorpay":
        assert s.razorpay_key_id and s.razorpay_key_secret  # the settings validator guarantees it
        return RazorpayGateway(s.razorpay_key_id, s.razorpay_key_secret, s.payment_webhook_secret)
    return MockGateway(s.payment_webhook_secret)
