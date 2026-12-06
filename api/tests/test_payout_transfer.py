"""Automatic payouts: the claim, the send, failures and retries, the ceiling, TDS, and safety."""

import asyncio
from datetime import timedelta

import pytest
from factories.users import auth, make_user
from sqlalchemy import select
from test_payouts import DUE, ended_party, paid, run

from app.adapters.payouts import MockPayoutGateway
from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import BookingStatus, NotificationKind, PayoutStatus, ProfileStatus, Role
from app.models.host_account import HostAccount
from app.models.notification import Notification
from app.models.payout import Payout
from app.models.profile import Profile
from app.services import ledger, payout_transfer
from app.services import settings as platform_settings

BASE = "/api/v1"
NOW = DUE + timedelta(minutes=1)


async def set_setting(key, value):
    async with SessionLocal() as s:
        if key == "payout_mode":
            await platform_settings.set_payout_mode(s, value)
        else:
            await platform_settings.set_int(s, key, value)
        await s.commit()
    platform_settings.clear_cache()


async def host_with_handle(handle="host@okbank"):
    host = await make_user(verified=True, phone_verified=True)
    async with SessionLocal() as s:
        s.add(HostAccount(user_id=host.id, payout_handle=handle))
        await s.commit()
    return host


async def release_one(host=None, quantity=2):
    """A released payout of 95000 (two seats at 500, 5% commission) for a host with a handle."""
    host = host or await host_with_handle()
    party = await ended_party(host)
    await paid(party, BookingStatus.completed, quantity=quantity)
    assert (await run(DUE))["released"] == 1
    return host, await payout_of(party)


async def payout_of(party):
    async with SessionLocal() as s:
        return (await s.scalars(select(Payout).where(Payout.party_id == party.id))).one()


async def fresh(payout_id):
    async with SessionLocal() as s:
        return await s.get(Payout, payout_id)


async def notified(host):
    async with SessionLocal() as s:
        return (
            await s.scalars(
                select(Notification).where(
                    Notification.user_id == host.id,
                    Notification.kind == NotificationKind.payout_paid,
                )
            )
        ).all()


async def test_manual_mode_is_the_default_and_sends_nothing():
    _, payout = await release_one()
    gateway = MockPayoutGateway()
    assert await payout_transfer.transfer_due(gateway, NOW) == dict.fromkeys(
        ("paid", "pending", "failed", "skipped"), 0
    )
    assert gateway.calls == [] and (await fresh(payout.id)).status == PayoutStatus.released


async def test_auto_mode_sends_with_the_payout_id_as_key_pays_once_and_tells_the_host():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    gateway = MockPayoutGateway()
    assert (await payout_transfer.transfer_due(gateway, NOW))["paid"] == 1
    (call,) = gateway.calls
    assert call["key"] == str(payout.id) and call["amount_paise"] == 95000
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.paid and row.paid_at == NOW and row.attempts == 1
    assert row.payment_reference == gateway.sent[str(payout.id)].utr
    assert row.paid_by is None  # the system, not an admin
    assert len(await notified(host)) == 1
    assert (await payout_transfer.transfer_due(gateway, NOW + timedelta(days=1)))["paid"] == 0
    assert len(gateway.calls) == 1  # a paid payout is never sent again


async def test_the_host_gets_their_share_minus_tds_in_integer_paise_and_it_is_recorded():
    await set_setting("tds_bps", 100)  # 1%
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    assert (payout.amount_paise, payout.tds_paise) == (95000, 950)
    gateway = MockPayoutGateway()
    await payout_transfer.transfer_due(gateway, NOW)
    assert gateway.calls[0]["amount_paise"] == 95000 - 950
    async with SessionLocal() as s:
        await ledger.post_missing(s)
        await s.commit()
        bal = await ledger.balances(s)
        assert (bal["gateway_out"], bal["tds_withheld"], bal["host_payable"]) == (94050, 950, 0)
        assert (await ledger.reconcile(s)).ok


async def test_tds_rounds_half_up_to_whole_paise():
    from app.services.payouts import tds_paise

    assert tds_paise(1050, 10) == 1  # 1.05
    assert tds_paise(1049, 10) == 1  # 1.049
    assert tds_paise(1051, 50) == 5  # 5.255 rounds down: it is 5.255 -> 5
    assert tds_paise(95000, 0) == 0


async def test_two_runs_at_once_pay_a_payout_exactly_once():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()

    class Slow(MockPayoutGateway):
        async def send(self, **kw):
            await asyncio.sleep(0.2)  # both runs are in the middle of it
            return await super().send(**kw)

    gateway = Slow()
    outcomes = await asyncio.gather(
        payout_transfer.transfer_one(payout.id, gateway, NOW),
        payout_transfer.transfer_one(payout.id, gateway, NOW),
        payout_transfer.transfer_one(payout.id, gateway, NOW),
    )
    assert sorted(outcomes) == ["paid", "skipped", "skipped"]
    assert len(gateway.calls) == 1
    assert len(await notified(host)) == 1 and (await fresh(payout.id)).attempts == 1


async def test_two_whole_job_runs_at_once_pay_once():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    gateway = MockPayoutGateway()
    await asyncio.gather(
        payout_transfer.transfer_due(gateway, NOW), payout_transfer.transfer_due(gateway, NOW)
    )
    assert len(gateway.calls) == 1 and (await fresh(payout.id)).status == PayoutStatus.paid


async def test_a_crash_between_send_and_mark_is_safe_on_retry(monkeypatch):
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    gateway = MockPayoutGateway()
    real = payout_transfer._finish

    async def crash(*a, **kw):
        raise RuntimeError("worker died")

    monkeypatch.setattr(payout_transfer, "_finish", crash)
    with pytest.raises(RuntimeError):
        await payout_transfer.transfer_one(payout.id, gateway, NOW)
    assert (await fresh(payout.id)).status == PayoutStatus.processing  # sent, not yet marked
    monkeypatch.setattr(payout_transfer, "_finish", real)
    # not stale yet: another worker leaves it alone
    assert (await payout_transfer.transfer_due(gateway, NOW + timedelta(minutes=5)))["paid"] == 0
    stale = NOW + payout_transfer.LEASE + timedelta(seconds=1)
    assert (await payout_transfer.transfer_due(gateway, stale))["paid"] == 1
    assert len(gateway.sent) == 1  # the same key both times: the gateway paid once
    assert {c["key"] for c in gateway.calls} == {str(payout.id)}
    assert (await fresh(payout.id)).status == PayoutStatus.paid and len(await notified(host)) == 1


async def test_a_pending_transfer_is_settled_later_by_asking_never_by_sending_again():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    gateway = MockPayoutGateway(pending=True)
    assert (await payout_transfer.transfer_due(gateway, NOW))["pending"] == 1
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.processing and row.gateway_ref
    assert (await payout_transfer.transfer_due(gateway, NOW + timedelta(minutes=5)))["paid"] == 0
    later = NOW + payout_transfer.LEASE + timedelta(seconds=1)
    assert (await payout_transfer.transfer_due(gateway, later))["paid"] == 1
    assert len(gateway.calls) == 1  # polled, not re-sent
    assert (await fresh(payout.id)).status == PayoutStatus.paid


async def test_a_stuck_payout_is_still_settled_after_switching_to_manual():
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    gateway = MockPayoutGateway(pending=True)
    await payout_transfer.transfer_due(gateway, NOW)
    await set_setting("payout_mode", "manual")
    later = NOW + payout_transfer.LEASE + timedelta(seconds=1)
    assert (await payout_transfer.transfer_due(gateway, later))["paid"] == 1


async def test_a_refused_transfer_backs_off_then_succeeds():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    gateway = MockPayoutGateway(fail_times=2)
    assert (await payout_transfer.transfer_due(gateway, NOW))["failed"] == 1
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.failed and row.attempts == 1
    assert row.last_error and row.next_attempt_at == NOW + payout_transfer.BACKOFF[0]
    assert (await payout_transfer.transfer_due(gateway, NOW + timedelta(minutes=1)))["failed"] == 0
    assert len(gateway.calls) == 1  # too early: nothing was tried
    second = NOW + payout_transfer.BACKOFF[0]
    assert (await payout_transfer.transfer_due(gateway, second))["failed"] == 1
    assert (await fresh(payout.id)).next_attempt_at == second + payout_transfer.BACKOFF[1]
    third = second + payout_transfer.BACKOFF[1]
    assert (await payout_transfer.transfer_due(gateway, third))["paid"] == 1
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.paid and row.last_error is None and row.attempts == 3
    # the first attempt uses the plain payout id, later ones their own key
    assert [c["key"] for c in gateway.calls] == [str(payout.id), f"{payout.id}:2", f"{payout.id}:3"]


async def test_after_five_failures_it_waits_for_an_admin_who_can_retry(client):
    await set_setting("payout_mode", "auto")
    boss = await make_user(role=Role.admin)
    host, payout = await release_one()
    gateway = MockPayoutGateway(fail_times=99)
    at = NOW
    for _ in range(payout_transfer.MAX_ATTEMPTS):
        await payout_transfer.transfer_due(gateway, at)
        at += timedelta(days=1)
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.failed and row.attempts == 5 and row.next_attempt_at is None
    calls = len(gateway.calls)
    await payout_transfer.transfer_due(gateway, at + timedelta(days=30))
    assert len(gateway.calls) == calls  # given up: only an admin moves it now

    async def retry(who, reason="gateway was down"):
        return await client.post(
            f"{BASE}/admin/payouts/{payout.id}/retry", headers=auth(who), json={"reason": reason}
        )

    assert (await retry(host)).status_code == 403
    assert (await retry(boss, "no")).status_code == 422  # a reason is required
    assert (await retry(boss)).status_code == 204
    assert (await retry(boss)).status_code == 409  # it is released now, not failed
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.released and row.retry_from == 5
    gateway.fail_times = 0
    assert (await payout_transfer.transfer_due(gateway, at + timedelta(days=31)))["paid"] == 1
    assert gateway.calls[-1]["key"] == f"{payout.id}:6"  # a new key: the old one was refused
    async with SessionLocal() as s:
        audit = (await s.scalars(select(AuditLog).where(AuditLog.action == "payout.retry"))).one()
        assert audit.actor_id == boss.id and audit.data == {"reason": "gateway was down"}


async def test_a_payout_above_the_ceiling_waits_for_an_admin_approval(client):
    await set_setting("payout_mode", "auto")
    await set_setting("auto_payout_max_paise", 90000)  # the payout is 95000
    boss = await make_user(role=Role.admin)
    host, payout = await release_one()
    gateway = MockPayoutGateway()
    await payout_transfer.transfer_due(gateway, NOW)
    assert gateway.calls == [] and (await fresh(payout.id)).status == PayoutStatus.released
    url = f"{BASE}/admin/payouts/{payout.id}/approve"
    assert (
        await client.post(url, headers=auth(host), json={"reason": "looks fine"})
    ).status_code == 403
    assert (await client.post(url, json={"reason": "looks fine"})).status_code == 401
    queue = (
        await client.get(f"{BASE}/admin/finance/payouts?awaiting_approval=true", headers=auth(boss))
    ).json()
    assert [p["id"] for p in queue] == [str(payout.id)] and queue[0]["needs_approval"]
    assert (
        await client.post(url, headers=auth(boss), json={"reason": "checked the party"})
    ).status_code == 204
    assert (
        await client.post(url, headers=auth(boss), json={"reason": "again please"})
    ).status_code == 409
    assert (
        await client.get(f"{BASE}/admin/finance/payouts?awaiting_approval=true", headers=auth(boss))
    ).json() == []
    assert (await payout_transfer.transfer_due(gateway, NOW))["paid"] == 1
    async with SessionLocal() as s:
        audit = (await s.scalars(select(AuditLog).where(AuditLog.action == "payout.approve"))).one()
        assert audit.actor_id == boss.id and audit.data["reason"] == "checked the party"
        assert (await s.get(Payout, payout.id)).approved_by == boss.id


async def test_a_payout_an_admin_paid_by_hand_is_never_sent_again(client):
    await set_setting("payout_mode", "auto")
    boss = await make_user(role=Role.admin)
    host, payout = await release_one()
    body = {"items": [{"payout_id": str(payout.id), "reference": "UTR-BY-HAND"}]}
    assert (
        await client.post(f"{BASE}/admin/payouts/mark-paid", headers=auth(boss), json=body)
    ).json()["paid"] == 1
    gateway = MockPayoutGateway()
    assert (await payout_transfer.transfer_one(payout.id, gateway, NOW)) == "skipped"
    assert (await payout_transfer.transfer_due(gateway, NOW))["paid"] == 0
    assert gateway.calls == []
    assert (await fresh(payout.id)).payment_reference == "UTR-BY-HAND"


async def test_a_payout_being_sent_cannot_be_marked_paid_by_hand_but_a_failed_one_can(client):
    boss = await make_user(role=Role.admin)
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    gateway = MockPayoutGateway(pending=True)
    await payout_transfer.transfer_due(gateway, NOW)  # processing
    body = {"items": [{"payout_id": str(payout.id), "reference": "HAND123"}]}
    r = await client.post(f"{BASE}/admin/payouts/mark-paid", headers=auth(boss), json=body)
    assert r.json() == {"paid": 0, "skipped": 1}
    async with SessionLocal() as s:
        row = await s.get(Payout, payout.id)
        row.status = PayoutStatus.failed
        await s.commit()
    r = await client.post(f"{BASE}/admin/payouts/mark-paid", headers=auth(boss), json=body)
    assert r.json() == {"paid": 1, "skipped": 0}


@pytest.mark.parametrize("why", ["no handle", "changed", "suspended"])
async def test_the_host_safety_rules_still_apply_at_send_time(why):
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    async with SessionLocal() as s:
        account = await s.get(HostAccount, host.id)
        if why == "no handle":
            account.payout_handle = None
        elif why == "changed":
            account.payout_handle_changed_at = NOW - timedelta(days=1)
        else:
            (await s.get(Profile, host.id)).status = ProfileStatus.suspended
        await s.commit()
    gateway = MockPayoutGateway()
    assert (await payout_transfer.transfer_due(gateway, NOW))["skipped"] == 1
    assert gateway.calls == []
    row = await fresh(payout.id)
    assert row.status == PayoutStatus.released and row.last_error


async def test_a_payout_of_nothing_is_never_sent():
    await set_setting("payout_mode", "auto")
    host, payout = await release_one()
    async with SessionLocal() as s:
        (await s.get(Payout, payout.id)).amount_paise = 0
        await s.commit()
    gateway = MockPayoutGateway()
    assert (await payout_transfer.transfer_due(gateway, NOW))["paid"] == 0 and gateway.calls == []
