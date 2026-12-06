"""The RazorpayX and Route adapters (call shapes on a fake HTTP server), the mock, and webhooks."""

import base64
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from test_payout_transfer import NOW, notified, release_one, set_setting

from app.adapters.payouts import (
    MockPayoutGateway,
    PaymentShare,
    PayoutGatewayError,
    RazorpayRouteGateway,
    RazorpayXGateway,
    get_payout_gateway,
    parse_payout_event,
    sign_webhook,
)
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.enums import PayoutStatus
from app.models.host_account import HostAccount
from app.models.payment import WebhookEvent
from app.models.payout import Payout
from app.services import payout_transfer

AUTH = "Basic " + base64.b64encode(b"rzp_key:rzp_secret").decode()


class FakeRazorpay:
    """An httpx.MockTransport that records every request and answers from `routes`."""

    def __init__(self, routes):
        self.routes, self.seen = routes, []
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request):
        body = json.loads(request.content) if request.content else None
        self.seen.append((request.method, request.url.path, body, request.headers))
        answer = self.routes[(request.method, request.url.path)]
        if callable(answer):
            answer = answer(body)
        status, payload = answer if isinstance(answer, tuple) else (200, answer)
        return httpx.Response(status, json=payload)

    def calls(self, method, path):
        return [s for s in self.seen if s[0] == method and s[1] == path]


def x_routes(payout_status="processed", **extra):
    return {
        ("POST", "/v1/contacts"): {"id": "cont_1"},
        ("POST", "/v1/fund_accounts"): {"id": "fa_1"},
        ("POST", "/v1/payouts"): {"id": "pout_1", "status": payout_status, "utr": "UTR9", **extra},
        ("GET", "/v1/payouts/pout_1"): {"id": "pout_1", "status": "processed", "utr": "UTR9"},
    }


def razorpayx(fake):
    return RazorpayXGateway("rzp_key", "rzp_secret", "2323230012345", transport=fake.transport)


# ---------- RazorpayX call shapes ----------


async def test_razorpayx_creates_the_contact_and_a_vpa_fund_account():
    fake = FakeRazorpay(x_routes())
    host_id = uuid4()
    assert (
        await razorpayx(fake).recipient(host_id=host_id, name="Asha Rao", upi_id="asha@okbank")
        == "fa_1"
    )
    (_, _, contact, headers), (_, _, fund, _) = fake.seen
    assert headers["authorization"] == AUTH
    assert contact == {"name": "Asha Rao", "type": "vendor", "reference_id": str(host_id)}
    assert fund == {
        "contact_id": "cont_1",
        "account_type": "vpa",
        "vpa": {"address": "asha@okbank"},
    }


async def test_razorpayx_payout_is_upi_in_paise_with_the_idempotency_header():
    fake = FakeRazorpay(x_routes())
    payout_id = uuid4()
    result = await razorpayx(fake).send(
        payout_id=payout_id, recipient_id="fa_1", amount_paise=94050, idempotency_key=str(payout_id)
    )
    ((method, path, body, headers),) = fake.seen
    assert (method, path) == ("POST", "/v1/payouts")
    assert headers["x-payout-idempotency"] == str(payout_id) and headers["authorization"] == AUTH
    assert body == {
        "account_number": "2323230012345", "fund_account_id": "fa_1", "amount": 94050,
        "currency": "INR", "mode": "UPI", "purpose": "payout", "queue_if_low_balance": True,
        "reference_id": str(payout_id), "narration": "Project Party payout",
    }  # fmt: skip
    assert (result.status, result.utr, result.gateway_ref) == ("processed", "UTR9", "pout_1")


@pytest.mark.parametrize(
    ("raw", "ours"),
    [("processed", "processed"), ("queued", "pending"), ("pending", "pending"),
     ("processing", "pending"), ("scheduled", "pending"), ("failed", "failed"),
     ("reversed", "failed"), ("cancelled", "failed"), ("rejected", "failed")],
)  # fmt: skip
async def test_razorpayx_statuses_map_to_ours(raw, ours):
    fake = FakeRazorpay(x_routes(raw, status_details={"description": "bank said no"}))
    result = await razorpayx(fake).send(
        payout_id=uuid4(), recipient_id="fa_1", amount_paise=100, idempotency_key="k"
    )
    assert result.status == ours
    if ours == "failed":
        assert result.error == "bank said no"


async def test_razorpayx_status_poll_and_http_errors():
    fake = FakeRazorpay(
        x_routes() | {("GET", "/v1/payouts/pout_2"): (400, {"error": {"description": "bad id"}})}
    )
    gateway = razorpayx(fake)
    assert (await gateway.status("pout_1")).utr == "UTR9"
    with pytest.raises(PayoutGatewayError, match="400.*bad id"):
        await gateway.status("pout_2")
    boom = RazorpayXGateway(
        "k",
        "s",
        "1",
        transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("x"))),
    )
    with pytest.raises(PayoutGatewayError, match="could not be reached"):
        await boom.status("pout_1")
    with pytest.raises(PayoutGatewayError):
        await gateway.release("pout_1")  # RazorpayX has no hold


async def test_the_fund_account_is_created_once_per_host_and_again_for_a_new_upi_id():
    await set_setting("payout_mode", "auto")
    fake = FakeRazorpay(x_routes())
    gateway = razorpayx(fake)
    host, first = await release_one()
    await payout_transfer.transfer_one(first.id, gateway, NOW)
    assert (
        len(fake.calls("POST", "/v1/contacts")) == 1 and len(fake.calls("POST", "/v1/payouts")) == 1
    )
    async with SessionLocal() as s:
        account = await s.get(HostAccount, host.id)
        assert (account.payout_fund_account_id, account.payout_fund_account_handle) == (
            "fa_1",
            "host@okbank",
        )
    # a second payout for the same host reuses the saved fund account
    from test_payouts import DUE, ended_party, paid, run

    from app.models.enums import BookingStatus

    second_party = await ended_party(host)
    await paid(second_party, BookingStatus.completed)
    await run(DUE + timedelta(days=1))
    async with SessionLocal() as s:
        second = (await s.scalars(select(Payout).where(Payout.party_id == second_party.id))).one()
    await payout_transfer.transfer_one(second.id, gateway, NOW + timedelta(days=1))
    assert (
        len(fake.calls("POST", "/v1/contacts")) == 1 and len(fake.calls("POST", "/v1/payouts")) == 2
    )
    assert fake.calls("POST", "/v1/payouts")[1][2]["fund_account_id"] == "fa_1"
    # the host changes their UPI id: a new fund account for the new id
    async with SessionLocal() as s:
        (await s.get(HostAccount, host.id)).payout_handle = "new@okbank"
        await s.commit()
    third_party = await ended_party(host)
    await paid(third_party, BookingStatus.completed)
    await run(DUE + timedelta(days=2))
    async with SessionLocal() as s:
        third = (await s.scalars(select(Payout).where(Payout.party_id == third_party.id))).one()
    await payout_transfer.transfer_one(third.id, gateway, NOW + timedelta(days=2))
    assert len(fake.calls("POST", "/v1/contacts")) == 2
    assert fake.calls("POST", "/v1/fund_accounts")[1][2]["vpa"] == {"address": "new@okbank"}


async def test_a_refusal_from_razorpayx_marks_the_payout_failed_with_the_reason():
    await set_setting("payout_mode", "auto")
    fake = FakeRazorpay(
        x_routes() | {("POST", "/v1/payouts"): (400, {"error": {"description": "Invalid VPA"}})}
    )
    _, payout = await release_one()
    assert await payout_transfer.transfer_one(payout.id, razorpayx(fake), NOW) == "failed"
    row = await _fresh(payout.id)
    assert row.status == PayoutStatus.failed and "Invalid VPA" in row.last_error


async def test_a_stuck_processing_payout_is_reconciled_by_polling_after_15_minutes():
    await set_setting("payout_mode", "auto")
    fake = FakeRazorpay(x_routes("queued"))
    gateway = razorpayx(fake)
    host, payout = await release_one()
    assert (await payout_transfer.transfer_due(gateway, NOW))["pending"] == 1
    assert (await _fresh(payout.id)).gateway_ref == "pout_1"
    assert (await payout_transfer.transfer_due(gateway, NOW + timedelta(minutes=14)))["paid"] == 0
    assert fake.calls("GET", "/v1/payouts/pout_1") == []
    assert (await payout_transfer.transfer_due(gateway, NOW + timedelta(minutes=16)))["paid"] == 1
    row = await _fresh(payout.id)
    assert (row.status, row.payment_reference) == (PayoutStatus.paid, "UTR9")
    assert len(fake.calls("POST", "/v1/payouts")) == 1  # asked, never re-sent
    assert len(await notified(host)) == 1


async def _fresh(payout_id):
    async with SessionLocal() as s:
        return await s.get(Payout, payout_id)


# ---------- Route ----------


def route_routes(over=None):
    routes = {
        ("GET", "/v1/payments/pay_1/transfers"): {"items": []},
        ("POST", "/v1/payments/pay_1/transfers"): {"items": [{"id": "trf_1", "status": "created"}]},
        ("GET", "/v1/payments/pay_2/transfers"): {"items": []},
        ("POST", "/v1/payments/pay_2/transfers"): {"items": [{"id": "trf_2", "status": "created"}]},
        ("GET", "/v1/transfers/trf_1"): {
            "id": "trf_1",
            "status": "processed",
            "recipient_settlement_id": "setl_1",
        },
        ("GET", "/v1/transfers/trf_2"): {"id": "trf_2", "status": "processed"},
        ("PATCH", "/v1/transfers/trf_1"): {"id": "trf_1", "status": "created"},
        ("PATCH", "/v1/transfers/trf_2"): {"id": "trf_2", "status": "created"},
    }
    return routes | (over or {})


def route(fake):
    return RazorpayRouteGateway("rzp_key", "rzp_secret", transport=fake.transport)


async def test_route_creates_one_transfer_per_payment_and_can_hold_then_release():
    fake = FakeRazorpay(route_routes())
    until = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
    result = await route(fake).send(
        payout_id=uuid4(), recipient_id="acc_host", amount_paise=90000, idempotency_key="k1",
        payments=[PaymentShare("pay_1", 50000), PaymentShare("pay_2", 40000)], hold_until=until,
    )  # fmt: skip
    assert (result.status, result.gateway_ref) == ("pending", "trf_1,trf_2")
    first, second = (
        c[2]["transfers"][0]
        for c in (
            fake.calls("POST", "/v1/payments/pay_1/transfers")[0],
            fake.calls("POST", "/v1/payments/pay_2/transfers")[0],
        )
    )
    assert first["account"] == "acc_host" and first["amount"] == 50000 and second["amount"] == 40000
    assert first["on_hold"] is True and first["on_hold_until"] == int(until.timestamp())
    assert first["currency"] == "INR" and fake.seen[0][3]["authorization"] == AUTH
    released = await route(fake).release("trf_1,trf_2")
    patches = [s for s in fake.seen if s[0] == "PATCH"]
    assert [p[2] for p in patches] == [{"on_hold": False}, {"on_hold": False}]
    assert released.status == "pending"


async def test_route_without_a_hold_and_a_repeat_with_the_same_key_makes_no_second_transfer():
    fake = FakeRazorpay(route_routes())
    gateway = route(fake)
    kwargs = dict(payout_id=uuid4(), recipient_id="acc_host", amount_paise=50000, idempotency_key="k1",
                  payments=[PaymentShare("pay_1", 50000)])  # fmt: skip
    await gateway.send(**kwargs)
    body = fake.calls("POST", "/v1/payments/pay_1/transfers")[0][2]["transfers"][0]
    assert body["on_hold"] is False and "on_hold_until" not in body
    tag = body["notes"]["tag"]
    # the transfer already exists (a crash after the call): it is found, not made again
    fake.routes[("GET", "/v1/payments/pay_1/transfers")] = {
        "items": [{"id": "trf_1", "status": "processed", "notes": {"tag": tag}}]
    }
    again = await gateway.send(**kwargs)
    assert len(fake.calls("POST", "/v1/payments/pay_1/transfers")) == 1
    assert again.status == "processed"


async def test_route_status_and_guards():
    fake = FakeRazorpay(route_routes())
    gateway = route(fake)
    done = await gateway.status("trf_1,trf_2")
    assert (done.status, done.utr) == ("processed", "setl_1")
    with pytest.raises(PayoutGatewayError, match="do not add up"):
        await gateway.send(payout_id=uuid4(), recipient_id="a", amount_paise=10, idempotency_key="k",
                           payments=[PaymentShare("pay_1", 5)])  # fmt: skip
    with pytest.raises(PayoutGatewayError, match="linked account"):
        await gateway.recipient(host_id=uuid4(), name="x", upi_id="x@y")
    failed = FakeRazorpay(
        route_routes({("GET", "/v1/transfers/trf_1"): {"id": "trf_1", "status": "failed"}})
    )
    assert (await route(failed).status("trf_1")).status == "failed"


async def test_a_payout_through_route_is_split_over_the_party_payments():
    await set_setting("payout_mode", "auto")
    fake = FakeRazorpay({})
    host, payout = await release_one(quantity=2)  # one payment of 100000 -> host 95000
    async with SessionLocal() as s:
        account = await s.get(HostAccount, host.id)
        account.payout_fund_account_id = "acc_host"  # onboarded as a linked account
        await s.commit()
        from app.models.payment import Payment

        pid = (await s.scalars(select(Payment.gateway_payment_id))).one()
    fake.routes = {
        ("GET", f"/v1/payments/{pid}/transfers"): {"items": []},
        ("POST", f"/v1/payments/{pid}/transfers"): {
            "items": [{"id": "trf_9", "status": "created"}]
        },
    }
    assert await payout_transfer.transfer_one(payout.id, route(fake), NOW) == "pending"
    sent = fake.calls("POST", f"/v1/payments/{pid}/transfers")[0][2]["transfers"][0]
    assert sent["amount"] == 95000 and sent["account"] == "acc_host"
    assert (await _fresh(payout.id)).gateway_ref == "trf_9"


# ---------- the mock and the choice ----------


async def test_the_mock_is_deterministic_and_idempotent():
    gateway = MockPayoutGateway()
    args = dict(payout_id=uuid4(), recipient_id="fa", amount_paise=500, idempotency_key="same")
    one, two = await gateway.send(**args), await gateway.send(**args)
    assert one == two and one.utr and len(gateway.sent) == 1 and len(gateway.calls) == 2
    assert (await MockPayoutGateway().send(**args)).utr == one.utr


def test_the_provider_is_chosen_by_config(monkeypatch):
    s = get_settings()
    assert isinstance(get_payout_gateway(), MockPayoutGateway)
    monkeypatch.setattr(s, "razorpay_key_id", "k")
    monkeypatch.setattr(s, "razorpay_key_secret", "s")
    monkeypatch.setattr(s, "payout_provider", "route")
    assert isinstance(get_payout_gateway(), RazorpayRouteGateway)
    monkeypatch.setattr(s, "payout_provider", "razorpayx")
    with pytest.raises(PayoutGatewayError, match="RAZORPAYX_ACCOUNT_NUMBER"):
        get_payout_gateway()
    monkeypatch.setattr(s, "razorpayx_account_number", "123")
    assert isinstance(get_payout_gateway(), RazorpayXGateway)
    monkeypatch.setattr(s, "payout_provider", "mock")
    monkeypatch.setattr(s, "environment", "production")
    with pytest.raises(PayoutGatewayError, match="outside dev"):
        get_payout_gateway()  # the mock pays nobody: never outside dev


# ---------- webhooks ----------


def payout_event(payout_id, name="payout.processed", gateway_ref="pout_1", **entity):
    return json.dumps(
        {
            "event": name, "created_at": 1,
            "payload": {"payout": {"entity": {
                "id": gateway_ref, "reference_id": str(payout_id), "utr": "UTRWEB1", **entity,
            }}},
        }
    ).encode()  # fmt: skip


async def post_event(client, body, event_id="evt_1", secret=None):
    sig = sign_webhook(body, secret or get_settings().payment_webhook_secret)
    return await client.post(
        "/api/v1/webhooks/payments", content=body,
        headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
    )  # fmt: skip


async def processing_payout():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    await payout_transfer.transfer_due(MockPayoutGateway(pending=True), NOW)
    row = await _fresh(payout.id)
    assert row.status == PayoutStatus.processing
    return host, row


async def test_payout_processed_webhook_marks_paid_with_the_utr_once(client):
    host, payout = await processing_payout()
    body = payout_event(payout.id, gateway_ref=payout.gateway_ref)
    r = await post_event(client, body)
    assert r.status_code == 200 and r.json() == {"status": "processed"}
    row = await _fresh(payout.id)
    assert (row.status, row.payment_reference) == (PayoutStatus.paid, "UTRWEB1")
    assert len(await notified(host)) == 1
    assert (await post_event(client, body)).json() == {"status": "duplicate"}  # a replay
    assert len(await notified(host)) == 1
    async with SessionLocal() as s:
        assert (
            len(
                (
                    await s.scalars(
                        select(WebhookEvent).where(WebhookEvent.provider == "razorpayx")
                    )
                ).all()
            )
            == 1
        )


async def test_a_webhook_with_a_bad_signature_changes_nothing(client):
    _, payout = await processing_payout()
    body = payout_event(payout.id, gateway_ref=payout.gateway_ref)
    r = await post_event(client, body, secret="not-the-secret")
    assert r.status_code == 400 and r.json()["code"] == "invalid_signature"
    assert (await _fresh(payout.id)).status == PayoutStatus.processing


@pytest.mark.parametrize("name", ["payout.failed", "payout.reversed"])
async def test_payout_failed_or_reversed_webhook_fails_it_for_a_retry(client, name):
    _, payout = await processing_payout()
    body = payout_event(
        payout.id, name, payout.gateway_ref, status_details={"description": "bank down"}
    )
    assert (await post_event(client, body)).status_code == 200
    row = await _fresh(payout.id)
    assert row.status == PayoutStatus.failed and row.last_error == "bank down"
    assert row.next_attempt_at is not None  # the job retries it with backoff


async def test_a_late_failure_for_an_older_attempt_is_ignored(client):
    _, payout = await processing_payout()
    body = payout_event(payout.id, "payout.failed", "pout_OLD")
    await post_event(client, body)
    assert (await _fresh(payout.id)).status == PayoutStatus.processing


async def test_a_reversal_after_paid_is_flagged_not_silently_undone(client):
    _, payout = await processing_payout()
    await post_event(client, payout_event(payout.id, gateway_ref=payout.gateway_ref), "e1")
    await post_event(client, payout_event(payout.id, "payout.reversed", payout.gateway_ref), "e2")
    row = await _fresh(payout.id)
    assert row.status == PayoutStatus.paid and "check by hand" in row.last_error


async def test_unknown_payout_and_other_payout_events_are_ignored(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(
        s, "payment_provider", "razorpay"
    )  # the real gateway ignores what it does not know
    monkeypatch.setattr(s, "razorpay_key_id", "k")
    monkeypatch.setattr(s, "razorpay_key_secret", "s")
    assert (await post_event(client, payout_event(uuid4()), "e3")).json() == {"status": "ignored"}
    other = json.dumps({"event": "payout.initiated", "payload": {}}).encode()
    assert (await post_event(client, other, "e4")).json() == {"status": "ignored"}


def test_payout_events_parse():
    pid = uuid4()
    ev = parse_payout_event(
        payout_event(pid, "payout.reversed", status_details={"description": "x"})
    )
    assert (ev.status, ev.payout_id, ev.error) == ("failed", pid, "x")
    assert parse_payout_event(json.dumps({"event": "payment.captured"}).encode()) is None


def test_production_config_refuses_automatic_payouts_without_a_real_provider():
    from app.core.config import Settings

    good = dict(
        environment="production", enforce_trust_gates=True, enforce_consent=True,
        jwt_secret="x" * 40, payment_webhook_secret="y" * 40,
        web_base_url="https://app.example.com", payment_provider="razorpay",
        razorpay_key_id="rzp_test_x", razorpay_key_secret="s" * 20,
    )  # fmt: skip
    assert Settings(**good).payout_mode == "manual"  # type: ignore[arg-type]
    for bad in (
        {"payout_mode": "auto"},  # the mock pays nobody
        {"payout_provider": "razorpayx"},  # no account number
        {"payout_provider": "paypal"},
    ):
        with pytest.raises(ValueError):
            Settings(**(good | bad))  # type: ignore[arg-type]
    ok = good | {
        "payout_provider": "razorpayx",
        "razorpayx_account_number": "123",
        "payout_mode": "auto",
    }
    assert Settings(**ok).payout_provider == "razorpayx"  # type: ignore[arg-type]
