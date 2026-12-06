from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.adapters.payments import PaymentGateway, get_gateway
from app.adapters.payouts import parse_payout_event
from app.core.db import DbSession
from app.core.errors import ApiError
from app.services.payments import handle_event
from app.services.payout_transfer import apply_payout_event

router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/payments")
async def payments_webhook(
    request: Request,
    session: DbSession,
    gateway: Annotated[PaymentGateway, Depends(get_gateway)],
) -> dict[str, str]:
    """The only way a payment is confirmed. The signature covers the raw body bytes."""
    body = await request.body()
    # The mock signs into X-Signature, Razorpay into X-Razorpay-Signature: same HMAC scheme.
    signature = request.headers.get("X-Razorpay-Signature") or request.headers.get(
        "X-Signature", ""
    )
    if not gateway.verify_webhook(body, signature):
        raise ApiError(400, "invalid_signature", "Invalid signature.")
    try:  # RazorpayX payout events share this URL and signature
        payout_event = parse_payout_event(body, request.headers.get("X-Razorpay-Event-Id"))
    except (ValueError, KeyError, TypeError):
        raise ApiError(400, "invalid_payload", "Malformed event.") from None
    if payout_event is not None:
        return {"status": await apply_payout_event(session, payout_event)}
    try:
        event = gateway.parse_event(body, request.headers.get("X-Razorpay-Event-Id"))
    except (ValueError, KeyError, TypeError):
        raise ApiError(400, "invalid_payload", "Malformed event.") from None
    if event is None:
        return {"status": "ignored"}
    return {"status": await handle_event(session, event)}
