"""Ways a host could be paid twice, or paid when they should not be (found in review)."""

from datetime import timedelta

from test_payout_transfer import NOW, fresh, release_one, set_setting
from test_payouts import run

from app.adapters.payouts import MockPayoutGateway, PayoutEvent, PayoutGatewayError
from app.core.db import SessionLocal
from app.models.enums import PayoutStatus, ProfileStatus
from app.models.host_account import HostAccount
from app.models.payout import Payout
from app.models.profile import Profile
from app.services import payout_transfer


async def test_the_release_job_leaves_a_payout_in_flight_alone_so_it_is_sent_once():
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    gw = MockPayoutGateway(pending=True)
    assert (await payout_transfer.transfer_due(gw, NOW))["pending"] == 1
    await run(NOW + timedelta(minutes=2))  # the five-minute release job runs again
    assert (await fresh(payout.id)).status == PayoutStatus.processing
    await payout_transfer.transfer_due(gw, NOW + timedelta(minutes=3))
    assert len(gw.calls) == 1


async def test_the_release_job_does_not_reset_a_failed_payout():
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    assert (await payout_transfer.transfer_due(MockPayoutGateway(fail_times=1), NOW))["failed"] == 1
    await run(NOW + timedelta(minutes=1))
    assert (await fresh(payout.id)).status == PayoutStatus.failed


async def test_a_retry_checks_the_host_again_new_handle_and_suspension():
    await set_setting("payout_mode", "auto")
    host, _ = await release_one()
    gw = MockPayoutGateway(fail_times=1)
    assert (await payout_transfer.transfer_due(gw, NOW))["failed"] == 1
    later = NOW + timedelta(minutes=6)
    async with SessionLocal() as s:
        acc = await s.get(HostAccount, host.id)
        prof = await s.get(Profile, host.id)
        assert acc is not None and prof is not None
        acc.payout_handle = "attacker@okbank"
        acc.payout_handle_changed_at = later - timedelta(minutes=1)
        prof.status = ProfileStatus.suspended
        await s.commit()
    assert (await payout_transfer.transfer_due(gw, later))["paid"] == 0
    assert "attacker@okbank" not in gw.recipients


class TimeoutAfterSend(MockPayoutGateway):
    """The bank took the payout, but our read timed out."""

    def __init__(self) -> None:
        super().__init__()
        self.first = True

    async def send(self, **kw):  # type: ignore[no-untyped-def]
        r = await super().send(**kw)
        if self.first:
            self.first = False
            raise PayoutGatewayError("The payment gateway could not be reached.", uncertain=True)
        return r


async def test_a_timeout_is_not_a_refusal_the_retry_uses_the_same_key():
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    gw = TimeoutAfterSend()
    assert (await payout_transfer.transfer_due(gw, NOW))["pending"] == 1
    assert (await fresh(payout.id)).status == PayoutStatus.processing
    await payout_transfer.transfer_due(gw, NOW + timedelta(minutes=6))  # lease not over: nothing
    await payout_transfer.transfer_due(gw, NOW + timedelta(minutes=16))
    assert (await fresh(payout.id)).status == PayoutStatus.paid
    assert [k for k, v in gw.sent.items() if v.status == "processed"] == [str(payout.id)]


async def test_in_auto_mode_the_csv_lists_only_payouts_the_job_gave_up_on(client):
    from factories.users import auth, make_user

    from app.models.enums import Role

    boss = await make_user(role=Role.admin)
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    r = await client.get("/api/v1/admin/payouts/export", headers=auth(boss))
    assert str(payout.id) not in r.text  # released: the job will send it
    async with SessionLocal() as s:
        row = await s.get(Payout, payout.id)
        assert row is not None
        row.status, row.next_attempt_at = PayoutStatus.failed, None  # out of automatic tries
        await s.commit()
    r = await client.get("/api/v1/admin/payouts/export", headers=auth(boss))
    assert str(payout.id) in r.text


async def test_a_late_failure_webhook_for_an_earlier_attempt_changes_nothing():
    await set_setting("payout_mode", "auto")
    _, payout = await release_one()
    assert (await payout_transfer.transfer_due(MockPayoutGateway(pending=True), NOW))[
        "pending"
    ] == 1
    async with SessionLocal() as s:
        row = await s.get(Payout, payout.id)
        assert row is not None and row.gateway_ref
        await payout_transfer.apply_payout_event(
            s, PayoutEvent("evt_old", payout.id, "pout_from_an_earlier_try", "failed", error="x")
        )
        await s.commit()
    assert (await fresh(payout.id)).status == PayoutStatus.processing
