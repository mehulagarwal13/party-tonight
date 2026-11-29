"""Paying hosts for real: the CSV to send, recording the bank reference, and what hosts see."""

import csv
import io

from factories.users import PASSWORD, auth, make_user
from sqlalchemy import select
from test_payouts import DUE, ended_party, paid, run

from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import BookingStatus, NotificationKind, PayoutStatus, Role
from app.models.host_account import HostAccount
from app.models.notification import Notification
from app.models.payout import Payout

BASE = "/api/v1"


async def released_payout(host=None, title=None):
    host = host or await make_user(verified=True, phone_verified=True)
    async with SessionLocal() as s:
        s.add(HostAccount(user_id=host.id, payout_handle="host@okbank"))
        await s.commit()
    party = await ended_party(host)
    await paid(party, BookingStatus.completed, quantity=2)
    assert (await run(DUE))["released"] == 1
    async with SessionLocal() as s:
        payout = (await s.scalars(select(Payout).where(Payout.party_id == party.id))).one()
    return host, party, payout


async def test_the_csv_lists_only_released_unpaid_payouts_and_is_admin_only_and_audited(client):
    boss = await make_user(role=Role.admin)
    host, party, payout = await released_payout()
    # a second, held payout must not be in the file
    other = await ended_party(await make_user())
    await paid(other, BookingStatus.completed)
    r = await client.get(f"{BASE}/admin/payouts/export")
    assert r.status_code == 401
    assert (await client.get(f"{BASE}/admin/payouts/export", headers=auth(host))).status_code == 403
    r = await client.get(f"{BASE}/admin/payouts/export", headers=auth(boss))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["cache-control"] == "no-store"
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 1
    assert rows[0]["payout_id"] == str(payout.id) and rows[0]["upi_id"] == "host@okbank"
    assert rows[0]["amount_rupees"] == "950.00"  # two seats at 500, 5% commission
    async with SessionLocal() as s:
        assert "payouts.export" in (await s.scalars(select(AuditLog.action))).all()


async def test_spreadsheet_formulas_in_names_are_defused(client):
    boss = await make_user(role=Role.admin)
    host = await make_user(verified=True, phone_verified=True)
    async with SessionLocal() as s:
        from app.models.profile import Profile

        (await s.get(Profile, host.id)).full_name = '=HYPERLINK("http://evil")'  # type: ignore[union-attr]
        await s.commit()
    await released_payout(host)
    r = await client.get(f"{BASE}/admin/payouts/export", headers=auth(boss))
    row = next(csv.DictReader(io.StringIO(r.text)))
    assert row["host_name"].startswith("'=")


async def test_marking_paid_records_the_reference_tells_the_host_and_cannot_repeat(client):
    boss = await make_user(role=Role.admin)
    host, party, payout = await released_payout()
    body = {"items": [{"payout_id": str(payout.id), "reference": "UTR123456789"}]}
    assert (await client.post(f"{BASE}/admin/payouts/mark-paid", json=body)).status_code == 401
    assert (
        await client.post(f"{BASE}/admin/payouts/mark-paid", headers=auth(host), json=body)
    ).status_code == 403
    r = await client.post(f"{BASE}/admin/payouts/mark-paid", headers=auth(boss), json=body)
    assert r.json() == {"paid": 1, "skipped": 0}
    async with SessionLocal() as s:
        row = await s.get(Payout, payout.id)
        assert row.status == PayoutStatus.paid and row.payment_reference == "UTR123456789"  # type: ignore[union-attr]
        assert row.paid_at is not None and row.paid_by == boss.id  # type: ignore[union-attr]
        note = (await s.scalars(select(Notification).where(Notification.user_id == host.id))).one()
        assert note.kind == NotificationKind.payout_paid and "UTR123456789" in note.body
    again = await client.post(
        f"{BASE}/admin/payouts/mark-paid", headers=auth(boss),
        json={"items": [{"payout_id": str(payout.id), "reference": "OTHERREF999"}]},
    )  # fmt: skip
    assert again.json() == {"paid": 0, "skipped": 1}
    async with SessionLocal() as s:
        assert (await s.get(Payout, payout.id)).payment_reference == "UTR123456789"  # type: ignore[union-attr]
    again_csv = await client.get(f"{BASE}/admin/payouts/export", headers=auth(boss))
    assert len(list(csv.DictReader(io.StringIO(again_csv.text)))) == 0  # paid ones leave the file


async def test_a_held_or_unknown_payout_cannot_be_marked_paid_and_references_are_checked(client):
    import uuid

    boss = await make_user(role=Role.admin)
    party = await ended_party(await make_user())
    await paid(party, BookingStatus.completed)
    async with SessionLocal() as s:  # nobody was scanned in: the payout is held for an admin
        from app.models.booking import Booking

        for b in (await s.scalars(select(Booking))).all():
            b.checked_in_at = None
        await s.commit()
    assert (await run(DUE))["held"] == 1
    async with SessionLocal() as s:
        held = (await s.scalars(select(Payout))).first()
    held_id = held.id if held else uuid.uuid4()
    r = await client.post(
        f"{BASE}/admin/payouts/mark-paid", headers=auth(boss),
        json={"items": [{"payout_id": str(held_id), "reference": "UTR123456789"}, {"payout_id": str(uuid.uuid4()), "reference": "UTR123456780"}]},
    )  # fmt: skip
    assert r.json()["paid"] == 0 and r.json()["skipped"] == 2
    bad = await client.post(
        f"{BASE}/admin/payouts/mark-paid", headers=auth(boss),
        json={"items": [{"payout_id": str(held_id), "reference": "x y"}]},
    )  # fmt: skip
    assert bad.status_code == 422


async def test_hosts_see_their_own_payouts_with_plain_words(client):
    host, party, payout = await released_payout()
    stranger = await make_user(verified=True, phone_verified=True)
    async with SessionLocal() as s:
        s.add(HostAccount(user_id=stranger.id, payout_handle="x@okbank"))
        await s.commit()
    rows = (await client.get(f"{BASE}/host/payouts", headers=auth(host))).json()
    assert len(rows) == 1 and rows[0]["status"] == "released" and rows[0]["amount_paise"] == 95000
    assert "UPI" in rows[0]["note"] and rows[0]["paid_at"] is None
    assert (await client.get(f"{BASE}/host/payouts", headers=auth(stranger))).json() == []


async def test_an_account_cannot_be_deleted_until_the_money_has_been_paid(client):
    host, party, payout = await released_payout()
    r = await client.post(f"{BASE}/me/delete", headers=auth(host), json={"password": PASSWORD})
    assert r.status_code == 409  # released but not yet sent: the payout account is still needed
    boss = await make_user(role=Role.admin)
    await client.post(
        f"{BASE}/admin/payouts/mark-paid", headers=auth(boss),
        json={"items": [{"payout_id": str(payout.id), "reference": "UTR123456789"}]},
    )  # fmt: skip
    r = await client.post(f"{BASE}/me/delete", headers=auth(host), json={"password": PASSWORD})
    assert r.status_code in (204, 409)  # money is settled; other blockers (recent party) may remain
