import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.adapters.payments import MockGateway, RazorpayGateway
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.dispute import Dispute
from app.models.enums import (
    BookingStatus,
    DisputeStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    ReportCategory,
    Role,
)
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.review import Report
from app.services.host_trust import PAYOUT_DELAY_NEW
from app.services.payouts import release_due_payouts

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
gw = MockGateway(get_settings().payment_webhook_secret)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def admin():
    return await make_user(role=Role.admin)


# ---- chargebacks ----


async def paid_booking(status=BookingStatus.completed):
    host = await make_user(is_host=True)
    end = NOW - timedelta(days=5)
    party = await make_party(
        host, status=PartyStatus.completed, start_at=end - timedelta(hours=4), end_at=end,
        tiers=[("Regular", 50000, 20, 0)],
    )  # fmt: skip
    guest = await make_user()
    b = await make_booking(party, guest, status=status, commission_bps=500, checked_in_at=end)
    async with SessionLocal() as s:
        s.add(
            Payment(
                booking_id=b.id, gateway="mock", gateway_order_id=f"o_{b.id}",
                gateway_payment_id=f"pay_{b.id.hex[:8]}", status=PaymentStatus.captured,
                amount_paise=52500,
            )
        )  # fmt: skip
        await s.commit()
    return host, party, b, f"pay_{b.id.hex[:8]}"


def dispute_event(kind, payment_id, dispute_id="disp_1", event_id=None):
    return json.dumps(
        {
            "event_id": event_id or uuid.uuid4().hex, "type": kind, "order_id": "",
            "payment_id": payment_id, "amount_paise": 52500, "dispute_id": dispute_id,
            "reason": "fraudulent", "respond_by": (NOW + timedelta(days=7)).isoformat(),
        }
    ).encode()  # fmt: skip


async def send(client, body):
    return await client.post(
        "/api/v1/webhooks/payments", content=body, headers={"X-Signature": gw.sign(body)}
    )


async def run_payouts():
    async with SessionLocal() as s:
        out = await release_due_payouts(s, NOW + PAYOUT_DELAY_NEW)
        await s.commit()
    return out


async def test_an_open_chargeback_holds_the_party_payout_until_it_is_settled(client):
    host, party, b, pay = await paid_booking()
    r = await send(client, dispute_event("dispute.open", pay))
    assert r.status_code == 200, r.text
    assert (await run_payouts()) == {"released": 0, "paused": 1, "held": 0}
    async with SessionLocal() as s:
        assert (await s.scalar(select(Payout))).status == PayoutStatus.paused
    # the bank decides in our favour
    assert (await send(client, dispute_event("dispute.won", pay))).status_code == 200
    assert (await run_payouts())["released"] == 1


async def test_the_same_dispute_is_one_row_and_a_final_answer_is_not_reopened(client):
    _host, _party, _b, pay = await paid_booking()
    for kind in ("dispute.open", "dispute.open", "dispute.lost", "dispute.open"):
        assert (await send(client, dispute_event(kind, pay))).status_code == 200
    async with SessionLocal() as s:
        rows = (await s.scalars(select(Dispute))).all()
        assert len(rows) == 1 and rows[0].status == DisputeStatus.lost
        assert rows[0].resolved_at is not None and rows[0].reason == "fraudulent"
    replay = dispute_event("dispute.won", pay, event_id="same")
    assert (await send(client, replay)).json() == {"status": "processed"}
    assert (await send(client, replay)).json() == {"status": "duplicate"}


async def test_a_dispute_for_a_payment_we_do_not_know_is_refused(client):
    r = await send(client, dispute_event("dispute.open", "pay_nobody"))
    assert r.status_code == 400
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(Dispute)) == 0


def test_razorpay_dispute_events_are_understood():
    body = json.dumps(
        {
            "event": "payment.dispute.created", "created_at": 1700000000,
            "payload": {"dispute": {"entity": {
                "id": "disp_9", "payment_id": "pay_9", "amount": 52500,
                "reason_code": "fraudulent", "respond_by": 1700600000,
            }}},
        }
    ).encode()  # fmt: skip
    e = RazorpayGateway("k", "s", "w").parse_event(body, "evt_1")
    assert (e.type, e.dispute_id, e.payment_id, e.amount_paise, e.reason) == (
        "dispute.open",
        "disp_9",
        "pay_9",
        52500,
        "fraudulent",
    )
    assert e.respond_by == datetime.fromtimestamp(1700600000, UTC)
    won = body.replace(b"created", b"won")
    assert RazorpayGateway("k", "s", "w").parse_event(won, None).type == "dispute.won"
    odd = body.replace(b"created", b"something_new")
    assert RazorpayGateway("k", "s", "w").parse_event(odd, None) is None


async def test_an_admin_logs_and_settles_a_chargeback_by_hand_and_only_an_admin(client):
    a = await admin()
    _host, _party, b, _pay = await paid_booking()
    stranger = await make_user()
    body = {"booking_id": str(b.id), "amount_paise": 52500, "reason": "Bank chargeback, card lost"}
    assert (
        await client.post("/api/v1/admin/disputes", json=body, headers=auth(stranger))
    ).status_code == 403
    r = await client.post("/api/v1/admin/disputes", json=body, headers=auth(a))
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "open" and d["from_gateway"] is False and d["party_title"]
    assert (
        await client.get("/api/v1/admin/disputes", params={"status": "open"}, headers=auth(a))
    ).json()[0]["id"] == d["id"]
    r = await client.post(
        f"/api/v1/admin/disputes/{d['id']}/resolve",
        json={"status": "lost", "note": "No proof of attendance"},
        headers=auth(a),
    )
    assert r.json()["status"] == "lost" and r.json()["note"] == "No proof of attendance"
    bad = await client.post(
        f"/api/v1/admin/disputes/{d['id']}/resolve", json={"status": "open"}, headers=auth(a)
    )
    assert bad.status_code == 422
    nopay = await make_booking(await make_party(await make_user()), await make_user())
    r = await client.post(
        "/api/v1/admin/disputes", json={**body, "booking_id": str(nopay.id)}, headers=auth(a)
    )
    assert r.status_code == 404  # nothing was paid for that booking


# ---- the help desk ----


async def test_support_conversation_from_first_message_to_closed(client, freeze_time):
    a = await admin()
    guest = await make_user()
    r = await client.post(
        "/api/v1/support",
        json={
            "category": "payment",
            "subject": "Charged twice",
            "text": "I paid twice for one ticket.",
        },
        headers=auth(guest),
    )
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert r.json()["status"] == "open" and r.json()["messages"][0]["from_staff"] is False
    inbox = (
        await client.get("/api/v1/admin/support", params={"status": "open"}, headers=auth(a))
    ).json()
    assert inbox[0]["id"] == tid and inbox[0]["category"] == "payment"
    freeze_time(NOW + timedelta(minutes=5))  # messages are ordered by time
    reply = await client.post(
        f"/api/v1/admin/support/{tid}/reply",
        json={"text": "Sorry, we have refunded the extra charge."},
        headers=auth(a),
    )
    assert reply.status_code == 200 and reply.json()["status"] == "answered"
    from app.models.notification import Notification

    async with SessionLocal() as s:
        note = await s.scalar(select(Notification).where(Notification.user_id == guest.id))
        assert note is not None and note.kind.value == "support_reply"
    mine = (await client.get(f"/api/v1/me/support/{tid}", headers=auth(guest))).json()
    assert [m["from_staff"] for m in mine["messages"]] == [False, True]
    again = await client.post(
        f"/api/v1/me/support/{tid}/reply", json={"text": "Thank you!"}, headers=auth(guest)
    )
    assert again.json()["status"] == "open"  # back in our queue
    assert (
        await client.post(f"/api/v1/admin/support/{tid}/close", headers=auth(a))
    ).status_code == 204
    late = await client.post(
        f"/api/v1/me/support/{tid}/reply", json={"text": "One more thing"}, headers=auth(guest)
    )
    assert late.status_code == 409


async def test_support_is_private_limited_and_can_only_attach_my_own_booking(client):
    me, other = await make_user(), await make_user()
    r = await client.post(
        "/api/v1/support",
        json={"category": "other", "subject": "Hello there", "text": "A question."},
        headers=auth(me),
    )
    tid = r.json()["id"]
    assert (await client.get(f"/api/v1/me/support/{tid}", headers=auth(other))).status_code == 404
    assert (
        await client.post(
            f"/api/v1/me/support/{tid}/reply", json={"text": "hi there"}, headers=auth(other)
        )
    ).status_code == 404
    assert (await client.get("/api/v1/admin/support", headers=auth(me))).status_code == 403
    foreign = await make_booking(await make_party(await make_user()), other)
    r = await client.post(
        "/api/v1/support",
        json={
            "category": "booking",
            "subject": "Not mine",
            "text": "Trying to attach.",
            "booking_id": str(foreign.id),
        },
        headers=auth(me),
    )
    assert r.status_code == 404
    for i in range(4):  # five open at once is the most
        ok = await client.post(
            "/api/v1/support",
            json={"category": "other", "subject": f"Another {i}", "text": "Question here."},
            headers=auth(me),
        )
        assert ok.status_code == 201
    over = await client.post(
        "/api/v1/support",
        json={"category": "other", "subject": "Too many", "text": "Question here."},
        headers=auth(me),
    )
    assert over.status_code == 409


# ---- feature flags ----


async def test_flags_default_on_switch_off_and_roll_out_to_a_stable_share(client):
    a = await admin()
    people = [await make_user() for _ in range(40)]
    assert (await client.get("/api/v1/flags")).json()["transfers"] is True
    r = await client.put(
        "/api/v1/admin/flags/transfers",
        json={"enabled": True, "rollout_percent": 50, "note": "trial"},
        headers=auth(a),
    )
    assert r.status_code == 200 and r.json()["rollout_percent"] == 50
    first = [
        (await client.get("/api/v1/flags", headers=auth(u))).json()["transfers"] for u in people
    ]
    second = [
        (await client.get("/api/v1/flags", headers=auth(u))).json()["transfers"] for u in people
    ]
    assert first == second and 5 < sum(first) < 35  # stable, and roughly half
    assert (await client.get("/api/v1/flags")).json()[
        "transfers"
    ] is False  # signed out: not in a partial rollout
    await client.put(
        "/api/v1/admin/flags/transfers",
        json={"enabled": False, "rollout_percent": 100},
        headers=auth(a),
    )
    assert (await client.get("/api/v1/flags", headers=auth(people[0]))).json()["transfers"] is False
    assert (
        await client.put(
            "/api/v1/admin/flags/nonsense",
            json={"enabled": True, "rollout_percent": 5},
            headers=auth(a),
        )
    ).status_code == 404
    assert (
        await client.put(
            "/api/v1/admin/flags/transfers",
            json={"enabled": True, "rollout_percent": 101},
            headers=auth(a),
        )
    ).status_code == 422
    assert (
        await client.put(
            "/api/v1/admin/flags/transfers",
            json={"enabled": True, "rollout_percent": 5},
            headers=auth(people[0]),
        )
    ).status_code == 403


async def test_a_switched_off_feature_really_stops_working(client):
    a = await admin()
    host = await make_user(is_host=True)
    party = await make_party(host, start_at=NOW + timedelta(days=3))
    guest = await make_user()
    b = await make_booking(party, guest)
    await make_user(username="friend")
    for key in ("transfers", "announcements", "co_hosts"):
        await client.put(
            f"/api/v1/admin/flags/{key}",
            json={"enabled": False, "rollout_percent": 100},
            headers=auth(a),
        )
    r = await client.post(
        f"/api/v1/me/bookings/{b.id}/transfer", json={"username": "friend"}, headers=auth(guest)
    )
    assert r.status_code == 404 and r.json()["code"] == "feature_off"
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/announcements",
        json={"text": "Hello all"},
        headers=auth(host),
    )
    assert r.json()["code"] == "feature_off"
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/cohosts", json={"username": "friend"}, headers=auth(host)
    )
    assert r.json()["code"] == "feature_off"


# ---- how far people get ----


async def test_the_funnel_counts_real_steps_for_people_who_joined_in_the_window(client):
    a = await admin()
    host = await make_user(is_host=True, verified=True)
    party = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=2),
        end_at=NOW - timedelta(days=2) + timedelta(hours=4),
    )
    ann, ben, cy, dee = [
        await make_user(verified=(i > 0), phone_verified=(i > 0)) for i in range(4)
    ]
    await make_booking(party, ben, status=BookingStatus.pending_payment)
    await make_booking(party, cy, status=BookingStatus.confirmed)
    await make_booking(
        party, dee, status=BookingStatus.completed, checked_in_at=NOW - timedelta(days=2)
    )
    r = await client.get("/api/v1/admin/funnel", params={"days": 30}, headers=auth(a))
    assert r.status_code == 200, r.text
    steps = {s["step"]: s["people"] for s in r.json()["guests"]}
    assert steps["Joined"] >= 5 and steps["Identity verified"] >= 3
    assert (
        steps["Started a booking"] == 3
        and steps["Paid for a seat"] == 2
        and steps["Came to a party"] == 1
    )
    hosts = {s["step"]: s["people"] for s in r.json()["hosts"]}
    assert hosts["Started hosting"] == 1 and hosts["Went live"] == 1
    assert r.json()["bookings_started"] == 3 and r.json()["bookings_paid"] == 2
    assert (await client.get("/api/v1/admin/funnel", headers=auth(host))).status_code == 403


# ---- find and bulk ----


async def test_search_finds_parties_by_title_host_or_area_and_status(client):
    a = await admin()
    asha = await make_user(username="asha", is_host=True)
    await make_party(asha, title="Jazz night", area="Saket")
    await make_party(asha, title="Draft idea", status=PartyStatus.draft)
    await make_party(await make_user(username="ravi", is_host=True), title="Quiz", area="Dwarka")
    found = lambda **p: client.get("/api/v1/admin/parties-search", params=p, headers=auth(a))  # noqa: E731
    assert sorted(h["title"] for h in (await found(q="asha")).json()) == [
        "Draft idea",
        "Jazz night",
    ]
    assert [h["title"] for h in (await found(q="dwarka")).json()] == ["Quiz"]
    assert [h["title"] for h in (await found(status="draft")).json()] == ["Draft idea"]
    assert (await found(q="%")).json() == []
    assert (await client.get("/api/v1/admin/parties-search", headers=auth(asha))).status_code == 403


async def test_bulk_approve_reports_each_item_and_one_failure_does_not_stop_the_rest(client):
    a = await admin()
    host = await make_user(is_host=True)
    ready = [await make_party(host, status=PartyStatus.in_review) for _ in range(2)]
    missing = uuid.uuid4()
    r = await client.post(
        "/api/v1/admin/parties/bulk",
        json={
            "ids": [str(ready[0].id), str(missing), str(ready[1].id), str(ready[0].id)],
            "action": "approve",
        },
        headers=auth(a),
    )
    assert r.status_code == 200, r.text
    assert r.json()["done"] == [str(ready[0].id), str(ready[1].id)]  # once each, in order
    assert list(r.json()["failed"]) == [str(missing)]
    from app.models.party import Party

    async with SessionLocal() as s:
        assert {(await s.get(Party, p.id)).status for p in ready} == {PartyStatus.live}
    no_reason = await client.post(
        "/api/v1/admin/parties/bulk",
        json={"ids": [str(ready[0].id)], "action": "reject", "reason": ""},
        headers=auth(a),
    )
    assert no_reason.status_code == 422


async def test_bulk_dismiss_closes_many_reports(client):
    a = await admin()
    host = await make_user(is_host=True)
    party = await make_party(host)
    ids = []
    for _ in range(3):
        guest = await make_user()
        await make_booking(party, guest)
        async with SessionLocal() as s:
            rep = Report(
                reporter_id=guest.id,
                party_id=party.id,
                category=ReportCategory.other,
                details="Not great at all",
            )
            s.add(rep)
            await s.commit()
            ids.append(str(rep.id))
    r = await client.post(
        "/api/v1/admin/reports/bulk-dismiss",
        json={"ids": ids, "note": "Reviewed, no issue"},
        headers=auth(a),
    )
    assert r.status_code == 200 and len(r.json()["done"]) == 3 and r.json()["failed"] == {}
    again = await client.post(
        "/api/v1/admin/reports/bulk-dismiss", json={"ids": ids, "note": "Again"}, headers=auth(a)
    )
    assert again.json()["done"] == [] and len(again.json()["failed"]) == 3
