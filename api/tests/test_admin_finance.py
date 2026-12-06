"""The admin Finance screen, the new payout settings, and what a host sees of their payout."""

import pytest
from factories.users import auth, make_user
from sqlalchemy import select
from test_ledger import sale
from test_payout_transfer import NOW, release_one, set_setting
from test_payouts import DUE, ended_party, run

from app.adapters.payouts import MockPayoutGateway
from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import Role
from app.models.setting import Setting
from app.services import payout_transfer

BASE = "/api/v1"
URLS = ["/admin/finance/summary", "/admin/finance/payouts"]


@pytest.mark.parametrize("path", URLS)
async def test_finance_is_admin_only(client, path):
    host = await make_user()
    assert (await client.get(f"{BASE}{path}")).status_code == 401
    assert (await client.get(f"{BASE}{path}", headers=auth(host))).status_code == 403


async def test_the_summary_posts_first_and_shows_a_balance_sheet_that_reconciles(client):
    boss = await make_user(role=Role.admin)
    party = await ended_party(await make_user())
    await sale(party)  # 52500: host 47500, ours 5000
    await sale(party, topup=5000)
    await run(DUE)
    r = await client.get(f"{BASE}/admin/finance/summary", headers=auth(boss))
    assert r.status_code == 200
    body = r.json()  # nothing was posted before this call: the summary posts what is missing
    assert body["collected_paise"] == 52500 + 47500
    assert body["owed_to_hosts_paise"] == 47500 + 47750 and body["escrow_paise"] == 0
    assert body["revenue_paise"] == 5000 + 4750 and body["promo_funded_paise"] == 5000
    assert body["reconcile"] == {
        "ok": True, "difference_paise": 0, "expected_held_paise": 95250, "ledger_held_paise": 95250,
    }  # fmt: skip
    assert body["payout_mode"] == "manual" and body["tds_bps"] == 0
    assert body["payouts_by_status"]["released"] == {"count": 1, "paise": 95250}


async def test_failed_payouts_are_listed_with_attempts_and_the_reason(client):
    await set_setting("payout_mode", "auto")
    boss = await make_user(role=Role.admin)
    _, payout = await release_one()
    await payout_transfer.transfer_due(MockPayoutGateway(fail_times=1), NOW)
    summary = (await client.get(f"{BASE}/admin/finance/summary", headers=auth(boss))).json()
    (row,) = summary["failed"]
    assert row["id"] == str(payout.id) and row["attempts"] == 1 and "refused" in row["last_error"]
    assert summary["payouts_by_status"]["failed"]["count"] == 1
    rows = (
        await client.get(f"{BASE}/admin/finance/payouts?status=failed", headers=auth(boss))
    ).json()
    assert [x["id"] for x in rows] == [str(payout.id)]
    listing = (await client.get(f"{BASE}/admin/payouts", headers=auth(boss))).json()
    assert listing[0]["status"] == "failed" and listing[0]["attempts"] == 1


async def test_retry_and_approve_refuse_the_wrong_state_and_unknown_ids(client):
    import uuid

    boss = await make_user(role=Role.admin)
    _, payout = await release_one()  # released, not failed
    body = {"reason": "trying it out"}
    r = await client.post(f"{BASE}/admin/payouts/{payout.id}/retry", headers=auth(boss), json=body)
    assert r.status_code == 409 and r.json()["code"] == "not_failed"
    ghost = uuid.uuid4()
    for action in ("retry", "approve"):
        r = await client.post(
            f"{BASE}/admin/payouts/{ghost}/{action}", headers=auth(boss), json=body
        )
        assert r.status_code == 404
    async with SessionLocal() as s:
        assert (await s.scalars(select(AuditLog))).all() == []  # a refused action leaves no trace


async def test_payout_settings_can_be_changed_audited_and_are_guarded_against_typos(client):
    boss = await make_user(role=Role.admin)
    url = f"{BASE}/admin/settings"
    r = await client.patch(
        url,
        headers=auth(boss),
        json={"payout_mode": "auto", "auto_payout_max_paise": 5_000_000, "tds_bps": 10},
    )
    assert r.status_code == 200
    assert (r.json()["payout_mode"], r.json()["auto_payout_max_paise"], r.json()["tds_bps"]) == (
        "auto",
        5_000_000,
        10,
    )
    async with SessionLocal() as s:
        rows = {x.key: x.value for x in await s.scalars(select(Setting))}
        audit = (
            await s.scalars(select(AuditLog).where(AuditLog.action == "settings.update"))
        ).one()
    assert rows == {"payout_mode": "auto", "auto_payout_max_paise": "5000000", "tds_bps": "10"}
    assert audit.data["payout_mode"] == "auto"
    for bad in (
        {"payout_mode": "sometimes"}, {"tds_bps": 2001}, {"tds_bps": -1},
        {"auto_payout_max_paise": -5}, {"auto_payout_max_paise": 10**10},
    ):  # fmt: skip
        assert (await client.patch(url, headers=auth(boss), json=bad)).status_code == 422
    host = await make_user()
    assert (await client.patch(url, headers=auth(host), json={"tds_bps": 5})).status_code == 403


async def test_a_host_sees_each_payout_as_a_timeline_with_the_tds_withheld(client):
    await set_setting("tds_bps", 100)
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()

    async def mine():
        return (await client.get(f"{BASE}/host/payouts", headers=auth(host))).json()[0]

    row = await mine()
    assert (row["status"], row["amount_paise"], row["tds_paise"], row["net_paise"]) == (
        "released",
        95000,
        950,
        94050,
    )
    assert [(s["label"], s["done"]) for s in row["timeline"]][:3] == [
        ("Held until the party is checked", True), ("Released", True), ("Sending to your UPI id", False),
    ]  # fmt: skip
    gateway = MockPayoutGateway(fail_times=1)
    await payout_transfer.transfer_due(gateway, NOW)
    row = await mine()
    assert row["status"] == "failed" and "we are on it" in row["note"].lower()
    assert row["timeline"][-1]["label"] == "Did not go through: we are on it"
    await payout_transfer.transfer_due(gateway, NOW + payout_transfer.BACKOFF[0])
    row = await mine()
    assert row["status"] == "paid" and row["reference"].startswith("MOCKUTR")
    assert row["timeline"][-1]["done"] and row["reference"] in row["timeline"][-1]["label"]
    assert [s["done"] for s in row["timeline"]] == [True, True, True, True]
