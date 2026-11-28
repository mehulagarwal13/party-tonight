import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import PASSWORD, auth, make_user
from sqlalchemy import select
from test_payouts import DUE, ended_party, paid

from app.adapters.payments import GatewayRefund
from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PaymentStatus,
    PayoutStatus,
    ProfileStatus,
    ReportCategory,
    Role,
)
from app.models.party import TicketTier
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.review import Report
from app.models.user import RefreshToken
from app.services import refunds

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


async def admin():
    return await make_user(role=Role.admin, username="boss")


async def actions():
    async with SessionLocal() as s:
        return [
            (a.action, a.target_type)
            for a in (
                await s.scalars(select(AuditLog).order_by(AuditLog.created_at, AuditLog.id))
            ).all()
        ]


# ---------- everything here is admin only ----------


async def test_every_admin_tool_is_admin_only(client):
    user, pid = await make_user(), uuid.uuid4()
    reason = {"reason": "A good reason"}
    calls = [
        client.get("/api/v1/admin/users", headers=auth(user)),
        client.post(f"/api/v1/admin/users/{pid}/suspend", headers=auth(user), json=reason),
        client.post(f"/api/v1/admin/users/{pid}/unsuspend", headers=auth(user), json=reason),
        client.get("/api/v1/admin/audit", headers=auth(user)),
        client.get("/api/v1/admin/reports", headers=auth(user)),
        client.post(
            f"/api/v1/admin/reports/{pid}/resolve",
            headers=auth(user),
            json={"outcome": "resolved", "notes": "done"},
        ),
        client.post(f"/api/v1/admin/bookings/{pid}/refund", headers=auth(user), json=reason),
        client.get("/api/v1/admin/payouts", headers=auth(user)),
        client.post("/api/v1/admin/payouts/run", headers=auth(user)),
        client.get("/api/v1/admin/settings", headers=auth(user)),
    ]
    for c in calls:
        assert (await c).status_code == 403
    assert (await client.get("/api/v1/admin/users")).status_code == 401


# ---------- people ----------


async def test_search_finds_people_by_email_username_or_name(client):
    boss = await admin()
    await make_user(username="asha_k", email="asha@example.com")
    await make_user(username="ravi", email="ravi@work.org")

    async def find(q):
        r = await client.get(
            "/api/v1/admin/users", headers=auth(boss), params={"q": q} if q else {}
        )
        return sorted(u["username"] for u in r.json())

    assert (
        await find("asha") == ["asha_k"]
        and await find("WORK.org") == ["ravi"]
        and await find("%") == []
    )
    assert await find(None) == ["asha_k", "boss", "ravi"]
    row = (
        await client.get("/api/v1/admin/users", headers=auth(boss), params={"q": "asha"})
    ).json()[0]
    assert {"id", "email", "role", "status", "verification_status", "strikes", "is_host"} <= set(
        row
    )
    assert "password_hash" not in row


async def test_suspending_locks_the_person_out_everywhere(client):
    boss, target = await admin(), await make_user(username="trouble", email="t@example.com")
    login = await client.post(
        "/api/v1/auth/login", json={"email": "t@example.com", "password": PASSWORD}
    )
    old_access, refresh = login.json()["access_token"], login.json()["refresh_token"]
    assert (
        await client.get("/api/v1/me", headers={"Authorization": f"Bearer {old_access}"})
    ).status_code == 200
    r = await client.post(
        f"/api/v1/admin/users/{target.id}/suspend",
        headers=auth(boss),
        json={"reason": "Harassed a guest"},
    )
    assert r.status_code == 204
    me = await client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {old_access}"}
    )  # the old token stops working at once
    assert me.status_code == 403 and me.json()["code"] == "suspended"
    assert (
        await client.post(
            "/api/v1/auth/login", json={"email": "t@example.com", "password": PASSWORD}
        )
    ).status_code == 403
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    ).status_code == 401  # sessions ended
    assert (
        await client.get("/api/v1/host/parties", headers=auth(target))
    ).status_code == 403  # also cannot host
    assert (
        await client.get("/api/v1/u/trouble")
    ).status_code == 404  # and their profile disappears
    async with SessionLocal() as s:
        assert (
            await s.scalars(
                select(RefreshToken).where(
                    RefreshToken.user_id == target.id, RefreshToken.revoked_at.is_(None)
                )
            )
        ).all() == []
    assert await actions() == [("user.suspend", "user")]


async def test_suspending_a_host_cancels_their_coming_parties_and_unsuspending_does_not_revive_them(
    client,
):
    boss, host = await admin(), await make_user()
    await make_party(host, title="Visible night", start_at=datetime.now(UTC) + timedelta(days=2))
    feed = lambda: client.get("/api/v1/parties")  # noqa: E731
    assert [i["title"] for i in (await feed()).json()["items"]] == ["Visible night"]
    await client.post(
        f"/api/v1/admin/users/{host.id}/suspend",
        headers=auth(boss),
        json={"reason": "Fake listings"},
    )
    assert (await feed()).json()["items"] == []
    r = await client.post(
        f"/api/v1/admin/users/{host.id}/unsuspend",
        headers=auth(boss),
        json={"reason": "Appeal accepted"},
    )
    assert r.status_code == 204 and (await feed()).json()["items"] == []  # cancelled for good
    assert (await client.get("/api/v1/me", headers=auth(host))).status_code == 200


async def test_suspension_rules(client):
    boss, other_admin, user = await admin(), await make_user(role=Role.admin), await make_user()
    reason = {"reason": "Because of reasons"}
    assert (
        await client.post(
            f"/api/v1/admin/users/{other_admin.id}/suspend", headers=auth(boss), json=reason
        )
    ).json()["code"] == "cannot_suspend"
    assert (
        await client.post(f"/api/v1/admin/users/{boss.id}/suspend", headers=auth(boss), json=reason)
    ).status_code == 403  # not yourself
    assert (
        await client.post(
            f"/api/v1/admin/users/{uuid.uuid4()}/suspend", headers=auth(boss), json=reason
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/admin/users/{user.id}/suspend", headers=auth(boss), json={"reason": "no"}
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/admin/users/{user.id}/unsuspend", headers=auth(boss), json=reason
        )
    ).json()["code"] == "no_change"
    assert (
        await client.post(f"/api/v1/admin/users/{user.id}/suspend", headers=auth(boss), json=reason)
    ).status_code == 204
    assert (
        await client.post(f"/api/v1/admin/users/{user.id}/suspend", headers=auth(boss), json=reason)
    ).json()["code"] == "no_change"
    assert await actions() == [("user.suspend", "user")]  # failed attempts left no trace


# ---------- reports ----------


async def test_reports_list_urgent_first_and_resolving_releases_the_payout(client):
    boss, guest, host = (
        await admin(),
        await make_user(username="guesty"),
        await make_user(username="hosty"),
    )
    party = await make_party(
        host,
        status=PartyStatus.completed,
        title="Quiz night",
        start_at=NOW - timedelta(days=3),
        end_at=NOW - timedelta(days=3) + timedelta(hours=4),
    )
    async with SessionLocal() as s:
        for urgent, cat in [
            (False, ReportCategory.other),
            (True, ReportCategory.safety),
            (False, ReportCategory.no_show),
        ]:
            s.add(
                Report(
                    reporter_id=guest.id,
                    party_id=party.id,
                    subject_id=host.id,
                    category=cat,
                    urgent=urgent,
                    details=cat.value,
                )
            )
        await s.commit()
    rows = (
        await client.get("/api/v1/admin/reports", headers=auth(boss), params={"status": "open"})
    ).json()
    assert rows[0]["urgent"] is True and rows[0]["category"] == "safety"
    assert (rows[0]["reporter"], rows[0]["subject"], rows[0]["party_title"]) == (
        "guesty",
        "hosty",
        "Quiz night",
    )
    assert {r["category"] for r in rows} == {"safety", "other", "no_show"}
    for r in rows:
        out = await client.post(
            f"/api/v1/admin/reports/{r['id']}/resolve",
            headers=auth(boss),
            json={"outcome": "resolved" if r["urgent"] else "dismissed", "notes": "Looked into it"},
        )
        assert out.status_code == 204
    assert (
        await client.get("/api/v1/admin/reports", headers=auth(boss), params={"status": "open"})
    ).json() == []
    closed = (
        await client.get(
            "/api/v1/admin/reports", headers=auth(boss), params={"status": "dismissed"}
        )
    ).json()
    assert len(closed) == 2 and closed[0]["admin_notes"] == "Looked into it"
    again = await client.post(
        f"/api/v1/admin/reports/{rows[0]['id']}/resolve",
        headers=auth(boss),
        json={"outcome": "resolved", "notes": "twice"},
    )
    assert again.status_code == 409 and again.json()["code"] == "already_closed"
    assert [a for a, _ in await actions()] == [
        "report.resolved",
        "report.dismissed",
        "report.dismissed",
    ]


async def test_report_resolution_input_is_validated(client):
    boss = await admin()
    rid = uuid.uuid4()
    for bad in (
        {"outcome": "later", "notes": "okay"},
        {"outcome": "resolved", "notes": ""},
        {"outcome": "resolved"},
    ):
        assert (
            await client.post(f"/api/v1/admin/reports/{rid}/resolve", headers=auth(boss), json=bad)
        ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/admin/reports/{rid}/resolve",
            headers=auth(boss),
            json={"outcome": "resolved", "notes": "fine"},
        )
    ).status_code == 404


# ---------- refunds ----------


class OkGateway:
    async def refund(self, *, payment_id, amount_paise, idempotency_key):
        return GatewayRefund(refund_id="gw_1", status="processed")


@pytest.fixture(autouse=True)
def fake_gateway(monkeypatch):
    monkeypatch.setattr(refunds, "get_gateway", lambda: OkGateway())


async def paid_booking(status=BookingStatus.confirmed, sold=1):
    host = await make_user()
    party = await make_party(
        host, start_at=NOW + timedelta(days=5), tiers=[("Regular", 50000, 20, sold)]
    )
    booking = await make_booking(party, await make_user(), status=status)
    async with SessionLocal() as s:
        (await s.get(Booking, booking.id)).fee_paise = 2500  # type: ignore[union-attr]
        s.add(
            Payment(
                booking_id=booking.id,
                gateway="mock",
                gateway_order_id=f"o_{booking.id}",
                gateway_payment_id=f"p_{booking.id}",
                status=PaymentStatus.captured,
                amount_paise=52500,
            )
        )
        await s.commit()
    return party, booking


async def test_an_admin_refund_gives_everything_back_and_frees_the_seat(client, freeze_time):
    freeze_time(NOW)
    boss = await admin()
    party, booking = await paid_booking()
    r = await client.post(
        f"/api/v1/admin/bookings/{booking.id}/refund",
        headers=auth(boss),
        json={"reason": "Event moved without notice"},
    )
    assert r.status_code == 200 and r.json() == {
        "booking_id": str(booking.id),
        "refunded_paise": 52500,
    }
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).status == BookingStatus.refunded  # type: ignore[union-attr]
        assert (
            await s.scalars(select(TicketTier.sold).where(TicketTier.party_id == party.id))
        ).one() == 0
        assert (await s.scalars(select(Payment.status))).one() == PaymentStatus.refunded
    log = await actions()
    assert log == [("booking.refund", "booking")]
    again = await client.post(
        f"/api/v1/admin/bookings/{booking.id}/refund",
        headers=auth(boss),
        json={"reason": "Trying twice"},
    )
    assert (
        again.status_code == 200 and again.json()["refunded_paise"] == 52500
    )  # idempotent: the same refund, no second payout


async def test_an_unpaid_or_unknown_booking_cannot_be_refunded(client, freeze_time):
    freeze_time(NOW)
    boss = await admin()
    party = await make_party(await make_user(), start_at=NOW + timedelta(days=5))
    unpaid = await make_booking(party, await make_user(), status=BookingStatus.pending_payment)
    r = await client.post(
        f"/api/v1/admin/bookings/{unpaid.id}/refund",
        headers=auth(boss),
        json={"reason": "Nothing to give"},
    )
    assert r.status_code == 409 and r.json()["code"] == "not_paid"
    assert (
        await client.post(
            f"/api/v1/admin/bookings/{uuid.uuid4()}/refund",
            headers=auth(boss),
            json={"reason": "Does not exist"},
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/admin/bookings/{unpaid.id}/refund", headers=auth(boss), json={"reason": "no"}
        )
    ).status_code == 422
    assert await actions() == []


# ---------- payouts and audit ----------


async def test_payouts_can_be_listed_and_run_by_an_admin(client, freeze_time):
    boss, host = await admin(), await make_user(username="hosty")
    party = await ended_party(host)
    await paid(party, quantity=2)
    freeze_time(DUE + timedelta(hours=1))
    out = await client.post("/api/v1/admin/payouts/run", headers=auth(boss))
    assert out.status_code == 200 and out.json() == {"released": 1, "paused": 0, "held": 0}
    rows = (await client.get("/api/v1/admin/payouts", headers=auth(boss))).json()
    assert len(rows) == 1 and rows[0]["host"] == "hosty" and rows[0]["amount_paise"] == 95000
    assert rows[0]["status"] == "released" and rows[0]["released_at"] is not None
    assert await actions() == [("payouts.run", "payouts")]
    async with SessionLocal() as s:
        assert (await s.scalars(select(Payout.status))).one() == PayoutStatus.released
    again = await client.post("/api/v1/admin/payouts/run", headers=auth(boss))
    assert again.json() == {"released": 0, "paused": 0, "held": 0}  # nothing left to release


async def test_the_audit_log_is_newest_first_and_filterable(client, freeze_time):
    boss, a, b = await admin(), await make_user(), await make_user()
    freeze_time(NOW)
    await client.post(
        f"/api/v1/admin/users/{a.id}/suspend", headers=auth(boss), json={"reason": "First one"}
    )
    freeze_time(NOW + timedelta(minutes=1))
    await client.post(
        f"/api/v1/admin/users/{b.id}/suspend", headers=auth(boss), json={"reason": "Second one"}
    )
    freeze_time(NOW + timedelta(minutes=2))
    await client.post(
        f"/api/v1/admin/users/{a.id}/unsuspend",
        headers=auth(boss),
        json={"reason": "Appeal accepted"},
    )
    rows = (await client.get("/api/v1/admin/audit", headers=auth(boss))).json()
    assert [r["action"] for r in rows] == ["user.unsuspend", "user.suspend", "user.suspend"]
    assert (
        rows[0]["actor"] == "boss"
        and rows[0]["data"] == {"reason": "Appeal accepted"}
        and rows[0]["target_id"] == str(a.id)
    )
    only = (
        await client.get(
            "/api/v1/admin/audit", headers=auth(boss), params={"action": "user.suspend"}
        )
    ).json()
    assert len(only) == 2
    assert (
        len(
            (
                await client.get("/api/v1/admin/audit", headers=auth(boss), params={"limit": 1})
            ).json()
        )
        == 1
    )
    assert (
        await client.get("/api/v1/admin/audit", headers=auth(boss), params={"limit": 0})
    ).status_code == 422


async def test_changing_platform_fees_is_audited(client):
    boss = await admin()
    r = await client.patch(
        "/api/v1/admin/settings", headers=auth(boss), json={"guest_fee_bps": 400}
    )
    assert r.status_code == 200
    assert await actions() == [("settings.update", "settings")]
    async with SessionLocal() as s:
        log = (await s.scalars(select(AuditLog))).one()
        assert log.data == {"guest_fee_bps": 400}
        assert (
            await s.scalars(select(Profile.status).where(Profile.user_id == boss.id))
        ).one() == ProfileStatus.active
