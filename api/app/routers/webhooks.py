from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.adapters.payments import PaymentGateway, get_gateway
from app.core.db import DbSession
from app.core.errors import ApiError
from app.services.payments import handle_event

router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/payments")
async def payments_webhook(
    request: Request,
    session: DbSession,
    gateway: Annotated[PaymentGateway, Depends(get_gateway)],
) -> dict[str, str]:
    """The only way a payment is confirmed. The signature covers the raw body bytes."""
    body = await request.body()
    if not gateway.verify_webhook(body, request.headers.get("X-Signature", "")):
        raise ApiError(400, "invalid_signature", "Invalid signature.")
    try:
        event = gateway.parse_event(body)
    except (ValueError, KeyError, TypeError):
        raise ApiError(400, "invalid_payload", "Malformed event.") from None
    return {"status": await handle_event(session, event)}
