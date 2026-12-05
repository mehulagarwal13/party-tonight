import uuid
from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select
from test_payouts import ended_party, paid

from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import ProfileStatus, ReviewRole, Role
from app.models.profile import Profile
from app.models.review import Review
from app.services import pricing

API = "/api/v1/admin"
REASON = {"reason": "A good reason"}


async def boss():
    return await make_user(role=Role.admin, username="boss")


async def audited(action: str) -> list[AuditLog]:
    async with SessionLocal() as s:
        return list(await s.scalars(select(AuditLog).where(AuditLog.action == action)))


async def test_every_console_tool_is_admin_only(client):
    user, pid = await make_user(), uuid.uuid4()
    calls = [
        client.get(f"{API}/bookings", headers=auth(user)),
        client.get(f"{API}/users/{pid}", headers=auth(user)),
        client.post(
            f"{API}/users/{pid}/credit", headers=auth(user), json={**REASON, "amount_paise": 500}
        ),
        client.post(f"{API}/users/{pid}/strike", headers=auth(user), json={**REASON, "change": 1}),
        client.put(f"{API}/hosts/{pid}/commission", headers=auth(user), json=REASON),
        client.get(f"{API}/ledger", headers=auth(user)),
        client.get(f"{API}/ledger/export", headers=auth(user)),
        client.get(f"{API}/reviews", headers=auth(user)),
        client.post(f"{API}/reviews/{pid}/delete", headers=auth(user), json=REASON),
        client.get(f"{API}/health", headers=auth(user)),
    ]
    for call in calls:
        assert (await call).status_code == 403


async def test_find_a_booking_by_id_email_or_party(client):
    admin, host = await boss(), await make_user()
    party = await ended_party(host, title="Rooftop Jam")
    b = await paid(party, refunded_ticket=10000)
    other = await paid(await ended_party(host, title="Other Night"))

    async def find(q):
        r = await client.get(f"{API}/bookings", params={"q": q}, headers=auth(admin))
        assert r.status_code == 200
        return r.json()

    [row] = await find(str(b.id))
    assert row["party_title"] == "Rooftop Jam"
    assert (row["paid_paise"], row["refunded_paise"], row["payment_status"]) == (
        50000,
        10000,
        "captured",
    )
    assert {r["id"] for r in await find("rooftop")} == {str(b.id)}
    async with SessionLocal() as s:
        email = await s.scalar(select(Profile.username).where(Profile.user_id == other.guest_id))
    assert {r["id"] for r in await find(email)} == {str(other.id)}
    assert await find("nobody-by-that-name") == []
    assert len(await find("")) == 2


async def test_user_detail_adds_up_what_the_person_did(client):
    admin, host = await boss(), await make_user(is_host=True)
    b = await paid(await ended_party(host), refunded_ticket=20000)
    r = await client.get(f"{API}/users/{b.guest_id}", headers=auth(admin))
    d = r.json()
    assert (d["bookings"], d["spent_paise"], d["parties_hosted"]) == (1, 30000, 0)
    assert d["recent_bookings"][0]["id"] == str(b.id)
    h = (await client.get(f"{API}/users/{host.id}", headers=auth(admin))).json()
    assert h["parties_hosted"] == 1 and h["is_host"]
    assert (await client.get(f"{API}/users/{uuid.uuid4()}", headers=auth(admin))).status_code == 404


async def test_credit_goes_to_the_wallet_with_an_audit_row_and_has_a_cap(client):
    admin, guest = await boss(), await make_user()
    url = f"{API}/users/{guest.id}/credit"
    ok = await client.post(url, headers=auth(admin), json={**REASON, "amount_paise": 25000})
    assert ok.json() == {"credit_paise": 25000}
    again = await client.post(url, headers=auth(admin), json={**REASON, "amount_paise": 100})
    assert again.json() == {"credit_paise": 25100}
    for bad in (0, 99, 500_001, -5):
        r = await client.post(url, headers=auth(admin), json={**REASON, "amount_paise": bad})
        assert r.status_code == 422
    assert len(await audited("user.credit")) == 2
    detail = (await client.get(f"{API}/users/{guest.id}", headers=auth(admin))).json()
    assert detail["credit_paise"] == 25100


async def test_strikes_go_up_and_down_but_never_below_zero(client):
    admin, host = await boss(), await make_user(is_host=True, strikes=1)
    url = f"{API}/users/{host.id}/strike"
    up = await client.post(url, headers=auth(admin), json={**REASON, "change": 1})
    assert up.json() == {"strikes": 2}
    for expected in (1, 0):
        r = await client.post(url, headers=auth(admin), json={**REASON, "change": -1})
        assert r.json() == {"strikes": expected}
    floor = await client.post(url, headers=auth(admin), json={**REASON, "change": -1})
    assert floor.status_code == 409 and floor.json()["code"] == "no_strikes"
    zero = await client.post(url, headers=auth(admin), json={**REASON, "change": 0})
    assert zero.status_code == 422


async def test_a_commission_deal_changes_the_next_price_and_can_be_ended(client):
    admin, host = await boss(), await make_user(is_host=True)
    url = f"{API}/hosts/{host.id}/commission"
    deal = await client.put(url, headers=auth(admin), json={**REASON, "bps": 200, "days": 30})
    assert deal.status_code == 200 and deal.json()["commission_bps_override"] == 200
    async with SessionLocal() as s:
        assert (await pricing.fees_for_host(s, host.id)).host_commission_bps == 200
    ended = await client.put(url, headers=auth(admin), json=REASON)
    assert ended.json() == {"commission_bps_override": None, "override_until": None}
    async with SessionLocal() as s:
        assert (await pricing.fees_for_host(s, host.id)).host_commission_bps != 200
    half = await client.put(url, headers=auth(admin), json={**REASON, "bps": 200})
    assert half.status_code == 422  # a deal always has an end date
    too_big = await client.put(url, headers=auth(admin), json={**REASON, "bps": 2600, "days": 5})
    assert too_big.status_code == 422
    guest = await make_user()
    not_host = await client.put(
        f"{API}/hosts/{guest.id}/commission",
        headers=auth(admin),
        json={**REASON, "bps": 1, "days": 1},
    )
    assert not_host.status_code == 404
    assert len(await audited("host.commission_deal")) == 2


async def test_ledger_lists_payments_and_the_csv_defuses_formulas(client):
    admin, host = await boss(), await make_user()
    await paid(await ended_party(host, title="=HYPERLINK(1)"), refunded_ticket=5000)
    rows = (await client.get(f"{API}/ledger", headers=auth(admin))).json()
    assert [(r["amount_paise"], r["refunded_paise"]) for r in rows] == [(50000, 5000)]
    csv_text = (await client.get(f"{API}/ledger/export", headers=auth(admin))).text
    assert "'=HYPERLINK(1)" in csv_text and "500.00,50.00" in csv_text
    assert len(await audited("ledger.export")) == 1


async def test_deleting_a_review_recomputes_the_average_and_keeps_the_text(client):
    admin, host, guest = await boss(), await make_user(), await make_user()
    party = await make_party(host)
    authors = [await make_user(), await make_user()]  # before the session: SQLite allows one writer
    async with SessionLocal() as s:
        ids = []
        for author, (stars, text) in zip(authors, ((5, "great"), (1, "rude spam")), strict=True):
            r = Review(
                party_id=party.id, author_id=author.id, subject_id=guest.id,
                role=ReviewRole.host_to_guest, stars=stars, text=text,
            )  # fmt: skip
            s.add(r)
            await s.flush()
            ids.append(r.id)
        p = await s.get(Profile, guest.id)
        p.rating_avg, p.rating_count = 3.0, 2
        await s.commit()
    listed = (await client.get(f"{API}/reviews", params={"q": "spam"}, headers=auth(admin))).json()
    assert [r["id"] for r in listed] == [str(ids[1])]
    gone = await client.post(f"{API}/reviews/{ids[1]}/delete", headers=auth(admin), json=REASON)
    assert gone.status_code == 204
    async with SessionLocal() as s:
        p = await s.get(Profile, guest.id)
        assert (p.rating_avg, p.rating_count) == (5.0, 1)
    [row] = await audited("review.delete")
    assert row.data["text"] == "rude spam"
    again = await client.post(f"{API}/reviews/{ids[1]}/delete", headers=auth(admin), json=REASON)
    assert again.status_code == 404


async def test_health_shows_stuck_things(client):
    admin, host = await boss(), await make_user()
    party = await make_party(host)
    from app.models.enums import BookingStatus

    await make_booking(
        party,
        await make_user(),
        status=BookingStatus.pending_payment,
        hold_expires_at=datetime.now(UTC) - timedelta(hours=1),
    )
    h = (await client.get(f"{API}/health", headers=auth(admin))).json()
    assert h["stale_holds"] == 1 and h["environment"] == "dev"
    assert h["emails_failed"] == 0 and h["last_webhook_at"] is None


async def test_nothing_changes_an_admin_or_an_erased_account(client):
    admin, other_admin = await boss(), await make_user(role=Role.admin)
    gone = await make_user(status=ProfileStatus.deleted)
    for target in (admin, other_admin):
        r = await client.post(
            f"{API}/users/{target.id}/credit",
            headers=auth(admin),
            json={**REASON, "amount_paise": 500},
        )
        assert r.status_code == 403 and r.json()["code"] == "cannot_change_admin"
        s = await client.post(
            f"{API}/users/{target.id}/strike", headers=auth(admin), json={**REASON, "change": 1}
        )
        assert s.status_code == 403
    r = await client.post(
        f"{API}/users/{gone.id}/credit", headers=auth(admin), json={**REASON, "amount_paise": 500}
    )
    assert r.status_code == 404


async def test_ledger_counts_only_money_taken_and_shows_refunds_once(client):
    from app.models.enums import PaymentStatus
    from app.models.payment import Payment

    admin, host = await boss(), await make_user()
    b = await paid(await ended_party(host), refunded_ticket=5000)
    async with SessionLocal() as s:  # an earlier failed attempt, and a second captured payment
        for status, key in ((PaymentStatus.failed, "f"), (PaymentStatus.captured, "c2")):
            s.add(
                Payment(
                    booking_id=b.id,
                    gateway="mock",
                    gateway_order_id=f"o_{key}_{b.id}",
                    status=status,
                    amount_paise=50000,
                )  # fmt: skip
            )
        await s.commit()
    rows = (await client.get(f"{API}/ledger", headers=auth(admin))).json()
    assert len(rows) == 2 and all(r["status"] != "failed" for r in rows)
    assert sorted(r["refunded_paise"] for r in rows) == [0, 5000]
