"""Paying hosts. The same shape as adapters/payments.py: a Protocol, a mock for dev and tests,
and the real Razorpay products behind it. Chosen by PAYOUT_PROVIDER (mock | razorpayx | route).

Money here is integer paise, exactly as the gateways take it. Every call that moves money carries an
idempotency key, so a retry after a crash can never pay twice.

- RazorpayXGateway: RazorpayX Payouts (https://razorpay.com/docs/x/). We hold the money in our own
  current account and send it to the host's UPI id.
- RazorpayRouteGateway: Razorpay Route (https://razorpay.com/docs/payments/route/). Razorpay itself
  holds the host's share and settles it to the host's linked account, so we never hold funds. This
  is the safer design under RBI payment-aggregator rules (see docs/MONEY-FLOW.md).
"""

import hashlib
import hmac
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol
from uuid import UUID

import httpx

from app.core.config import get_settings

log = logging.getLogger("payouts")

Outcome = Literal["processed", "pending", "failed"]


class PayoutGatewayError(Exception):
    """The gateway could not be reached or refused the call. Safe to show an admin.
    `uncertain`: no clear answer (timeout, 5xx), so the call may have gone through."""

    def __init__(self, message: str, *, uncertain: bool = False) -> None:
        super().__init__(message)
        self.uncertain = uncertain


@dataclass(frozen=True)
class PayoutResult:
    status: Outcome  # pending: accepted, the bank has not confirmed yet (poll `status` later)
    gateway_ref: str | None = None  # the gateway's id for it (kept so `status` can be asked)
    utr: str | None = None  # the bank reference, once processed
    error: str | None = None


@dataclass(frozen=True)
class PayoutEvent:
    """A signed gateway webhook about a payout we sent."""

    event_id: str
    payout_id: UUID  # ours: sent to the gateway as reference_id
    gateway_ref: str
    status: Literal["processed", "failed"]
    utr: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class PaymentShare:
    """Route only: a captured guest payment, and how much of it goes to this host."""

    payment_id: str
    amount_paise: int


class PayoutGateway(Protocol):
    needs_payments: bool  # Route pays out of guest payments; RazorpayX out of our own account
    recipient_per_handle: bool  # the saved recipient is tied to the UPI id (a new id = a new one)

    async def recipient(self, *, host_id: UUID, name: str, upi_id: str) -> str:
        """Create the host as a payee once; the id is saved on host_accounts and reused."""
        ...

    async def send(
        self, *, payout_id: UUID, recipient_id: str, amount_paise: int, idempotency_key: str,
        payments: Sequence[PaymentShare] = (), hold_until: datetime | None = None,
    ) -> PayoutResult:  # fmt: skip
        """Send the money. The same key always gives the same transfer (never a second one)."""
        ...

    async def status(self, gateway_ref: str) -> PayoutResult:
        """Where a pending transfer stands now (the poll that backs up a missed webhook)."""
        ...

    async def release(self, gateway_ref: str) -> PayoutResult:
        """Route only: let a transfer the gateway is holding go to the host."""
        ...


class MockPayoutGateway:
    """Free stand-in. Deterministic: the bank reference comes from the idempotency key. Tests can
    make it refuse (`fail_times`) or answer "pending" (`pending`), and read `calls`/`sent`."""

    needs_payments = False
    recipient_per_handle = True

    def __init__(self, *, fail_times: int = 0, pending: bool = False) -> None:
        self.fail_times, self.pending = fail_times, pending
        self.calls: list[dict[str, Any]] = []  # every send, in order
        self.sent: dict[str, PayoutResult] = {}  # idempotency key -> what we answered
        self.recipients: list[str] = []

    @staticmethod
    def _digest(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()[:12].upper()

    async def recipient(self, *, host_id: UUID, name: str, upi_id: str) -> str:
        self.recipients.append(upi_id)
        return f"mock_fa_{self._digest(upi_id)}"

    async def send(
        self, *, payout_id: UUID, recipient_id: str, amount_paise: int, idempotency_key: str,
        payments: Sequence[PaymentShare] = (), hold_until: datetime | None = None,
    ) -> PayoutResult:  # fmt: skip
        self.calls.append(
            {"payout_id": payout_id, "recipient_id": recipient_id, "amount_paise": amount_paise,
             "key": idempotency_key}
        )  # fmt: skip
        if idempotency_key in self.sent:  # a repeat is answered, never executed again
            return self.sent[idempotency_key]
        ref = f"mock_pout_{self._digest(idempotency_key)}"
        if self.fail_times > 0:
            self.fail_times -= 1
            result = PayoutResult("failed", ref, error="The mock gateway refused this transfer.")
        elif self.pending:
            result = PayoutResult("pending", ref)
        else:
            result = PayoutResult("processed", ref, utr=f"MOCKUTR{self._digest(idempotency_key)}")
        self.sent[idempotency_key] = result
        return result

    async def status(self, gateway_ref: str) -> PayoutResult:
        return PayoutResult("processed", gateway_ref, utr=f"MOCKUTR{self._digest(gateway_ref)}")

    async def release(self, gateway_ref: str) -> PayoutResult:
        return await self.status(gateway_ref)


class _RazorpayClient:
    API = "https://api.razorpay.com/v1"

    def __init__(
        self, key_id: str, key_secret: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._auth = (key_id, key_secret)
        self._transport = transport

    async def _call(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                auth=self._auth, timeout=20, transport=self._transport
            ) as client:
                response = await client.request(method, f"{self.API}{path}", **kw)
        except httpx.HTTPError as exc:
            log.warning("razorpay %s %s failed: %s", method, path, type(exc).__name__)
            raise PayoutGatewayError(
                "The payment gateway could not be reached.", uncertain=True
            ) from exc
        if response.status_code >= 400:
            try:
                why = str(response.json().get("error", {}).get("description", ""))
            except ValueError:
                why = ""
            log.warning("razorpay %s %s -> %s", method, path, response.status_code)
            raise PayoutGatewayError(
                f"Razorpay said {response.status_code}: {why}"[:280],
                uncertain=response.status_code >= 500,
            )
        return response.json()  # type: ignore[no-any-return]


class RazorpayXGateway(_RazorpayClient):
    """RazorpayX Payouts: contact and fund account (type vpa) once per host, then POST /payouts
    with mode=UPI. The `X-Payout-Idempotency` header makes a retry return the same payout."""

    needs_payments = False
    recipient_per_handle = True

    def __init__(
        self, key_id: str, key_secret: str, account_number: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:  # fmt: skip
        super().__init__(key_id, key_secret, transport)
        self._account = account_number

    async def recipient(self, *, host_id: UUID, name: str, upi_id: str) -> str:
        contact = await self._call(
            "POST", "/contacts",
            json={"name": name[:50] or "Host", "type": "vendor", "reference_id": str(host_id)},
        )  # fmt: skip
        fund = await self._call(
            "POST", "/fund_accounts",
            json={"contact_id": contact["id"], "account_type": "vpa", "vpa": {"address": upi_id}},
        )  # fmt: skip
        return str(fund["id"])

    async def send(
        self, *, payout_id: UUID, recipient_id: str, amount_paise: int, idempotency_key: str,
        payments: Sequence[PaymentShare] = (), hold_until: datetime | None = None,
    ) -> PayoutResult:  # fmt: skip
        made = await self._call(
            "POST", "/payouts",
            headers={"X-Payout-Idempotency": idempotency_key},
            json={
                "account_number": self._account, "fund_account_id": recipient_id,
                "amount": amount_paise, "currency": "INR", "mode": "UPI", "purpose": "payout",
                "queue_if_low_balance": True, "reference_id": str(payout_id),
                "narration": "Project Party payout",
            },
        )  # fmt: skip
        return self._result(made)

    async def status(self, gateway_ref: str) -> PayoutResult:
        return self._result(await self._call("GET", f"/payouts/{gateway_ref}"))

    async def release(self, gateway_ref: str) -> PayoutResult:
        raise PayoutGatewayError("RazorpayX has no hold: use the Route provider for that.")

    @staticmethod
    def _result(item: dict[str, Any]) -> PayoutResult:
        status = item.get("status")
        if status == "processed":
            return PayoutResult("processed", item["id"], utr=item.get("utr"))
        if status in ("failed", "reversed", "cancelled", "rejected"):
            why = (item.get("status_details") or {}).get("description") or f"Payout {status}."
            return PayoutResult("failed", item["id"], error=str(why)[:280])
        return PayoutResult("pending", item["id"])  # queued, pending, scheduled, processing


class RazorpayRouteGateway(_RazorpayClient):
    """Razorpay Route: a transfer from a guest payment to the host's linked account. Razorpay
    holds the money, so we never do. `hold_until` makes the gateway keep it (on_hold) until we call
    `release`. The host must first be onboarded as a linked account (KYC, v2 accounts API): its
    `acc_...` id is saved as the host's recipient id. See docs/MONEY-FLOW.md."""

    needs_payments = True
    recipient_per_handle = False
    _SEP = ","  # one payout can be several transfers (one per guest payment)

    async def recipient(self, *, host_id: UUID, name: str, upi_id: str) -> str:
        raise PayoutGatewayError(
            "This host is not a Razorpay linked account yet (Route needs the host's KYC). "
            "Save the account id on the host first: see docs/MONEY-FLOW.md."
        )

    async def send(
        self, *, payout_id: UUID, recipient_id: str, amount_paise: int, idempotency_key: str,
        payments: Sequence[PaymentShare] = (), hold_until: datetime | None = None,
    ) -> PayoutResult:  # fmt: skip
        if sum(p.amount_paise for p in payments) != amount_paise:
            raise PayoutGatewayError("The guest payments do not add up to this payout.")
        items = []
        for share in payments:
            item = await self._find_or_make(
                share, recipient_id, idempotency_key, payout_id, hold_until
            )
            items.append(item)
        return self._combine(items)

    async def _find_or_make(
        self,
        share: PaymentShare,
        account: str,
        key: str,
        payout_id: UUID,
        hold_until: datetime | None,
    ) -> dict[str, Any]:
        # Route has no idempotency header, so ours is a note: look for the transfer we may have
        # already made (a crash after the call, before we saved it) before making one.
        tag = hashlib.sha256(f"{key}:{share.payment_id}".encode()).hexdigest()[:40]
        listed = await self._call("GET", f"/payments/{share.payment_id}/transfers")
        for item in listed.get("items", []):
            if (item.get("notes") or {}).get("tag") == tag:
                return item  # type: ignore[no-any-return]
        transfer: dict[str, Any] = {
            "account": account, "amount": share.amount_paise, "currency": "INR",
            "notes": {"tag": tag, "payout_id": str(payout_id)},
            "on_hold": hold_until is not None,
        }  # fmt: skip
        if hold_until is not None:
            transfer["on_hold_until"] = int(hold_until.timestamp())
        made = await self._call(
            "POST", f"/payments/{share.payment_id}/transfers", json={"transfers": [transfer]}
        )
        return made["items"][0]  # type: ignore[no-any-return]

    def _combine(self, items: list[dict[str, Any]]) -> PayoutResult:
        ref = self._SEP.join(i["id"] for i in items)
        states = {i.get("status") for i in items}
        if states & {"failed", "reversed"}:
            return PayoutResult("failed", ref, error="Razorpay failed or reversed a transfer.")
        if states == {"processed"}:
            return PayoutResult(
                "processed", ref, utr=items[0].get("recipient_settlement_id") or ref[:60]
            )
        return PayoutResult("pending", ref)  # created: settles on Razorpay's schedule

    async def status(self, gateway_ref: str) -> PayoutResult:
        items = [await self._call("GET", f"/transfers/{i}") for i in gateway_ref.split(self._SEP)]
        return self._combine(items)

    async def release(self, gateway_ref: str) -> PayoutResult:
        items = [
            await self._call("PATCH", f"/transfers/{i}", json={"on_hold": False})
            for i in gateway_ref.split(self._SEP)
        ]
        return self._combine(items)


def parse_payout_event(body: bytes, event_id: str | None = None) -> PayoutEvent | None:
    """A RazorpayX payout webhook (payout.processed / payout.failed / payout.reversed), or None for
    anything else. The mock signs the same shape, so tests use the real format."""
    data = json.loads(body)
    kind = {
        "payout.processed": "processed", "payout.failed": "failed", "payout.reversed": "failed",
    }.get(data.get("event", ""))  # fmt: skip
    if kind is None:
        return None
    p = data["payload"]["payout"]["entity"]
    why = (p.get("status_details") or {}).get("description") or p.get("failure_reason")
    return PayoutEvent(
        event_id=event_id or f"rzpx:{data['event']}:{p['id']}:{data.get('created_at', '')}",
        payout_id=UUID(p["reference_id"]),
        gateway_ref=p["id"],
        status=kind,  # type: ignore[arg-type]
        utr=p.get("utr"),
        error=str(why)[:280] if why else None,
    )


def sign_webhook(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def get_payout_gateway() -> PayoutGateway:
    """Chosen by PAYOUT_PROVIDER. Outside dev the mock is refused: it would "pay" nobody."""
    s = get_settings()
    if s.payout_provider in ("razorpayx", "route"):
        if not (s.razorpay_key_id and s.razorpay_key_secret):
            raise PayoutGatewayError("Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.")
        if s.payout_provider == "route":
            return RazorpayRouteGateway(s.razorpay_key_id, s.razorpay_key_secret)
        if not s.razorpayx_account_number:
            raise PayoutGatewayError("Set RAZORPAYX_ACCOUNT_NUMBER to send payouts.")
        return RazorpayXGateway(
            s.razorpay_key_id, s.razorpay_key_secret, s.razorpayx_account_number
        )
    if s.environment != "dev":
        raise PayoutGatewayError("Set PAYOUT_PROVIDER=razorpayx (or route) outside dev.")
    return MockPayoutGateway()
