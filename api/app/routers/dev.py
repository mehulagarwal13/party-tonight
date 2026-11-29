"""Dev-only helpers. The router exists only when ENVIRONMENT=dev; elsewhere the module has no
`router`, so main.py never mounts it and the paths answer 404."""

import json
import uuid
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select

from app.adapters.payments import MockGateway
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError
from app.models.payment import Payment
from app.services.payments import handle_event

router: APIRouter | None = None

if get_settings().environment == "dev":
    router = APIRouter(prefix="/dev", tags=["dev"])

    @router.post("/mock-pay/{order_id}")
    async def mock_pay(
        order_id: str, session: DbSession, outcome: Literal["success", "fail"] = "success"
    ) -> dict[str, str]:
        """Pretend the gateway reports this order paid (or failed).

        It signs a real event and sends it through the same checks and handler as the
        webhook route. The frontend never marks a payment itself; it only calls this to
        stand in for the provider's checkout sheet.
        """
        payment = await session.scalar(select(Payment).where(Payment.gateway_order_id == order_id))
        if payment is None:
            raise ApiError(404, "not_found", "No such order.")
        gateway = MockGateway(get_settings().payment_webhook_secret)
        event_id = f"mock_evt_{uuid.uuid4().hex}"
        body = json.dumps(
            {
                "event_id": event_id,
                "type": "payment.captured" if outcome == "success" else "payment.failed",
                "order_id": order_id,
                "payment_id": f"mock_pay_{uuid.uuid4().hex}",
                "amount_paise": payment.amount_paise,
            }
        ).encode()
        assert gateway.verify_webhook(body, gateway.sign(body))
        event = gateway.parse_event(body)
        assert event is not None
        status = await handle_event(session, event)
        return {"status": status, "event_id": event_id, "order_id": order_id, "outcome": outcome}
