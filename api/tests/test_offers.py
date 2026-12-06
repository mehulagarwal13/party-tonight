import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.booking import Booking
from app.models.enums import BookingMode, BookingStatus, PaymentStatus, Role
from app.models.offer import Offer, OfferUse
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.promo import PromoCode
from app.services import bookings, promotions
from app.services.bookings import expire_due_holds
from app.services.payouts import party_money

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
PRICE = 50000  # Rs 500; the guest fee and the commission are both 5% by default


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def tier_of(party):
    async with SessionLocal() as s:
        return (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()


async def offer_row(offer_id) -> Offer:
    async with SessionLocal() as s:
        row = await s.get(Offer, uuid.UUID(offer_id))
        assert row is not None
        return row


async def uses_of(offer_id, guest) -> int:
    async with SessionLocal() as s:
        row = await s.get(OfferUse, (uuid.UUID(offer_id), guest.id))
        return row.used if row else 0


async def make_offer(client, admin, **over):
    body = {
        "title": "Weekend sale", "kind": "percent", "value": 20,
        "starts_at": (NOW - timedelta(hours=1)).isoformat(),
        "ends_at": (NOW + timedelta(days=1)).isoformat(),
        **over,
    }  # fmt: skip
    r = await client.post("/api/v1/admin/offers", json=body, headers=auth(admin))
    assert r.status_code == 201, r.text
    return r.json()


async def quote(client, guest, party, quantity=1, code=None):
    tier = await tier_of(party)
    return await client.post(
        "/api/v1/bookings/quote",
        json={"tier_id": str(tier.id), "quantity": quantity, "promo_code": code},
        headers=auth(guest),
    )


async def book(client, guest, party, quantity=1, code=None):
    tier = await tier_of(party)
    return await client.post(
        "/api/v1/bookings",
        json={"tier_id": str(tier.id), "quantity": quantity, "promo_code": code},
        headers=auth(guest),
    )


async def setup(price=PRICE, **kw):
    host = await make_user(is_host=True)
    party = await make_party(
        host, start_at=NOW + timedelta(days=5), tiers=[("Regular", price, 20, 0)], **kw
    )
    return host, party


@pytest.fixture
async def admin():
    return await make_user(role=Role.admin)


# ---- the discount itself ----


async def test_a_capped_percent_offer_is_applied_without_typing_anything(client, admin):
    _host, party = await setup()
    o = await make_offer(client, admin, value=20, max_discount_paise=5000, badge_text="FLASH")
    assert o["headline"] == "20% OFF up to ₹50"
    guest = await make_user()
    q = (await quote(client, guest, party)).json()
    assert (q["list_paise"], q["offer_paise"], q["ticket_paise"], q["fee_paise"]) == (
        50000, 5000, 45000, 2250,
    )  # fmt: skip
    assert (q["total_paise"], q["original_total_paise"], q["code"]) == (47250, 52500, None)
    assert (
        q["offer_message"] == "Offer applied: you save ₹50" and q["offer_title"] == "Weekend sale"
    )
    assert (await offer_row(o["id"])).used_paise == 0  # a quote claims nothing
    b = (await book(client, guest, party)).json()
    assert (b["discount_paise"], b["offer_paise"], b["total_paise"]) == (5000, 5000, 47250)
    async with SessionLocal() as s:
        row = (await s.scalars(select(Booking))).one()
        assert (row.offer_id, row.offer_paise, row.platform_credit_paise) == (
            uuid.UUID(o["id"]), 5000, 5000,
        )  # fmt: skip
    after = await offer_row(o["id"])
    assert (after.used_paise, after.redemptions) == (5000, 1)


async def test_a_flat_offer_never_takes_a_ticket_below_zero_and_a_free_ticket_confirms(
    client, admin
):
    _host, party = await setup(price=10000)
    await make_offer(client, admin, kind="flat", value=15000)
    r = await book(client, await make_user(), party)
    assert r.status_code == 201, r.text
    b = r.json()
    assert (b["ticket_paise"], b["total_paise"], b["offer_paise"]) == (0, 0, 10000)
    assert b["status"] == "confirmed"
    async with SessionLocal() as s:
        assert (await s.scalars(select(Booking))).one().platform_credit_paise == 10000


async def test_a_hundred_percent_offer_is_held_to_the_platform_ceiling(client, admin):
    _host, party = await setup(price=1_000_000)  # Rs 10,000
    await make_offer(client, admin, value=100)
    q = (await quote(client, await make_user(), party)).json()
    assert q["offer_paise"] == 200_000  # the ceiling, not Rs 10,000


async def test_the_minimum_ticket_decides_who_qualifies(client, admin):
    _host, party = await setup()
    await make_offer(client, admin, kind="flat", value=5000, min_ticket_paise=60000)
    guest = await make_user()
    assert (await quote(client, guest, party)).json()["offer_paise"] == 0
    assert (await quote(client, guest, party, quantity=2)).json()["offer_paise"] == 5000


async def test_the_window_includes_its_start_and_excludes_its_end(client, admin, freeze_time):
    _host, party = await setup()
    o = await make_offer(
        client, admin, kind="flat", value=5000,
        starts_at=(NOW + timedelta(hours=1)).isoformat(),
        ends_at=(NOW + timedelta(hours=3)).isoformat(),
    )  # fmt: skip
    guest = await make_user()

    async def saved():
        return (await quote(client, guest, party)).json()["offer_paise"]

    assert await saved() == 0  # not started
    freeze_time(NOW + timedelta(hours=1) - timedelta(seconds=1))
    assert await saved() == 0
    freeze_time(NOW + timedelta(hours=1))
    assert await saved() == 5000 and len((await client.get("/api/v1/offers/active")).json()) == 1
    freeze_time(NOW + timedelta(hours=3) - timedelta(seconds=1))
    assert await saved() == 5000
    freeze_time(NOW + timedelta(hours=3))
    assert await saved() == 0 and (await client.get("/api/v1/offers/active")).json() == []
    assert (await book(client, guest, party)).json()["offer_paise"] == 0
    assert (await offer_row(o["id"])).used_paise == 0


async def test_a_paused_or_ended_offer_gives_nothing(client, admin):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000)
    guest = await make_user()
    h = auth(admin)
    assert (
        await client.post(f"/api/v1/admin/offers/{o['id']}/pause", headers=h)
    ).status_code == 200
    assert (await quote(client, guest, party)).json()["offer_paise"] == 0
    assert (await client.get("/api/v1/offers/active")).json() == []
    assert (
        await client.post(f"/api/v1/admin/offers/{o['id']}/resume", headers=h)
    ).status_code == 200
    assert (await quote(client, guest, party)).json()["offer_paise"] == 5000
    assert (await client.post(f"/api/v1/admin/offers/{o['id']}/end", headers=h)).status_code == 200
    assert (await quote(client, guest, party)).json()["offer_paise"] == 0
    again = await client.post(f"/api/v1/admin/offers/{o['id']}/resume", headers=h)
    assert again.status_code == 409  # ended is final
    assert (
        await client.patch(f"/api/v1/admin/offers/{o['id']}", json={"value": 1}, headers=h)
    ).status_code == 409


# ---- budget and limits ----


async def test_the_budget_runs_out_and_the_offer_disappears(client, admin):
    _host, party = await setup()
    o = await make_offer(
        client, admin, kind="flat", value=5000, budget_paise=10000, per_user_limit=None
    )
    for _ in range(2):
        assert (await book(client, await make_user(), party)).json()["offer_paise"] == 5000
    third = await make_user()
    assert (await quote(client, third, party)).json()["offer_paise"] == 0
    assert (await client.get("/api/v1/offers/active")).json() == []
    assert (await book(client, third, party)).json()["offer_paise"] == 0
    assert (await offer_row(o["id"])).used_paise == 10000


async def test_parallel_bookings_cannot_overspend_the_budget(client, admin):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000, budget_paise=10000)
    guests = [await make_user() for _ in range(6)]
    results = await asyncio.gather(*(book(client, g, party) for g in guests))
    # a loser either saw the empty budget and paid full price, or lost the claim and got a 409
    assert {r.status_code for r in results} <= {201, 409}
    assert [r.json()["offer_paise"] for r in results if r.status_code == 201].count(5000) == 2
    assert {r.json()["code"] for r in results if r.status_code == 409} <= {"offer_changed"}
    row = await offer_row(o["id"])
    assert (row.used_paise, row.redemptions) == (10000, 2)
    async with SessionLocal() as s:
        assert await s.scalar(select(func.sum(Booking.offer_paise))) == 10000


async def test_the_per_guest_limit_is_enforced(client, admin):
    host, party = await setup()
    other = await make_party(host, start_at=NOW + timedelta(days=6))
    third = await make_party(host, start_at=NOW + timedelta(days=7))
    o = await make_offer(client, admin, kind="flat", value=5000, per_user_limit=2)
    guest = await make_user()
    assert (await book(client, guest, party)).json()["offer_paise"] == 5000
    assert (await book(client, guest, other)).json()["offer_paise"] == 5000
    assert (await quote(client, guest, third)).json()["offer_paise"] == 0
    assert (await book(client, guest, third)).json()["offer_paise"] == 0
    assert await uses_of(o["id"], guest) == 2


async def test_one_guest_cannot_beat_a_limit_of_one_with_parallel_bookings(client, admin):
    host, party = await setup()
    other = await make_party(host, start_at=NOW + timedelta(days=6))
    o = await make_offer(client, admin, kind="flat", value=5000, per_user_limit=1)
    guest = await make_user()
    t1, t2 = await tier_of(party), await tier_of(other)

    async def go(tier):
        async with SessionLocal() as s:
            try:
                b = await bookings.create_booking(s, guest.id, tier.id, 1)
                await s.commit()
                return b.offer_paise
            except Exception:
                await s.rollback()
                return None

    got = await asyncio.gather(go(t1), go(t2))
    assert sorted(g for g in got if g is not None) in ([5000], [0, 5000])
    assert await uses_of(o["id"], guest) == 1
    row = await offer_row(o["id"])
    async with SessionLocal() as s:
        assert row.used_paise == await s.scalar(select(func.sum(Booking.offer_paise)))


async def test_first_booking_only_is_refused_to_someone_who_has_been_to_a_party(client, admin):
    host, party = await setup()
    await make_offer(client, admin, kind="flat", value=5000, first_booking_only=True)
    regular = await make_user()
    await make_booking(await make_party(host, start_at=NOW + timedelta(days=6)), regular,
                       status=BookingStatus.completed)  # fmt: skip
    assert (await quote(client, regular, party)).json()["offer_paise"] == 0
    assert (await quote(client, await make_user(), party)).json()["offer_paise"] == 5000


# ---- scope ----


async def test_scope_parties_hosts_and_area(client, admin):
    host, party = await setup(area="Hauz Khas, South Delhi")
    other_host, other_party = await setup(area="Bandra, Mumbai")
    guest = await make_user()

    async def saved(p):
        return (await quote(client, guest, p)).json()["offer_paise"]

    by_party = await make_offer(client, admin, kind="flat", value=1000, scope="parties",
                                party_ids=[str(party.id)])  # fmt: skip
    assert (await saved(party), await saved(other_party)) == (1000, 0)
    await client.post(f"/api/v1/admin/offers/{by_party['id']}/end", headers=auth(admin))
    by_host = await make_offer(client, admin, kind="flat", value=2000, scope="hosts",
                               host_ids=[str(other_host.id)])  # fmt: skip
    assert (await saved(party), await saved(other_party)) == (0, 2000)
    await client.post(f"/api/v1/admin/offers/{by_host['id']}/end", headers=auth(admin))
    await make_offer(client, admin, kind="flat", value=3000, scope="area", area="  hauz KHAS ")
    assert (await saved(party), await saved(other_party)) == (3000, 0)
    cards = (await client.get("/api/v1/offers/active")).json()
    assert [(c["scope"], c["area"]) for c in cards] == [("area", "hauz KHAS")]
    assert host.id != other_host.id


async def test_the_public_list_carries_what_the_web_needs_to_match_parties(client, admin):
    host, party = await setup()
    await make_offer(client, admin, title="Party deal", kind="flat", value=10000, flash=True,
                     scope="parties", party_ids=[str(party.id)], badge_text="HOT")  # fmt: skip
    await make_offer(client, admin, title="Host deal", value=10, scope="hosts", priority=5,
                     host_ids=[str(host.id)])  # fmt: skip
    r = await client.get("/api/v1/offers/active")  # no sign-in needed
    assert r.status_code == 200
    host_card, party_card = r.json()  # most important first
    assert len(host_card["host_usernames"]) == 1  # what a feed card can match on
    assert host_card["host_ids"] == [str(host.id)] and host_card["headline"] == "10% OFF"
    assert party_card["party_ids"] == [str(party.id)] and party_card["headline"] == "₹100 OFF"
    assert (party_card["flash"], party_card["badge_text"]) == (True, "HOT")
    assert party_card["seconds_left"] == 24 * 3600  # made at NOW, ends a day later
    assert "budget_paise" not in party_card and "used_paise" not in party_card


async def test_for_party_shows_the_price_after_the_offer_per_viewer(client, admin):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000)
    r = await client.get(f"/api/v1/offers/for-party/{party.id}")  # anonymous
    assert r.status_code == 200
    body = r.json()
    assert body["offer"]["id"] == o["id"]
    assert (body["price_paise"], body["price_after_paise"]) == (50000, 45000)
    guest = await make_user()
    await book(client, guest, party)
    await client.post(
        f"/api/v1/me/bookings/{(await client.get('/api/v1/me/bookings', headers=auth(guest))).json()[0]['id']}/cancel",
        headers=auth(guest),
    )
    # the use came back with the cancelled unpaid booking, so it shows again
    seen = (await client.get(f"/api/v1/offers/for-party/{party.id}", headers=auth(guest))).json()
    assert seen["offer"] is not None
    missing = await client.get(f"/api/v1/offers/for-party/{uuid.uuid4()}")
    assert missing.status_code == 404


# ---- offer and code do not stack ----


async def platform_code(client, admin, code, value):
    r = await client.post(
        "/api/v1/admin/promo-codes", json={"code": code, "kind": "flat", "value": value},
        headers=auth(admin),
    )  # fmt: skip
    assert r.status_code == 201, r.text


async def code_used(code):
    async with SessionLocal() as s:
        return (await s.scalars(select(PromoCode).where(PromoCode.code == code))).one().used


@pytest.mark.parametrize(
    "code_value,winner,saved",
    [(3000, "offer", 5000), (5000, "offer", 5000), (8000, "code", 8000)],
)
async def test_the_guest_gets_whichever_saves_more_and_a_tie_goes_to_the_offer(
    client, admin, code_value, winner, saved
):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000)
    await platform_code(client, admin, "SAVE", code_value)
    guest = await make_user()
    q = (await quote(client, guest, party, code="save")).json()
    assert q["offer_paise"] + q["promo_paise"] == saved
    assert (q["offer_paise"] > 0) == (winner == "offer")
    assert q["code"] == (None if winner == "offer" else "SAVE")
    if winner == "offer":
        assert "better than your code" in q["offer_message"]
    b = (await book(client, guest, party, code="SAVE")).json()
    assert b["discount_paise"] == saved
    assert (await code_used("SAVE")) == (0 if winner == "offer" else 1)
    assert (await offer_row(o["id"])).used_paise == (5000 if winner == "offer" else 0)


async def test_an_invalid_code_is_still_refused_even_when_an_offer_applies(client, admin):
    _host, party = await setup()
    await make_offer(client, admin, kind="flat", value=5000)
    r = await quote(client, await make_user(), party, code="NOSUCHCODE")
    assert r.status_code == 422 and r.json()["code"] == "invalid_promo"


async def test_wallet_credit_applies_after_the_offer_under_the_half_cap(client, admin):
    from app.models.profile import Profile

    _host, party = await setup()
    await make_offer(client, admin, kind="flat", value=10000)
    guest = await make_user()
    async with SessionLocal() as s:
        (await s.get(Profile, guest.id)).credit_paise = 100000  # type: ignore[union-attr]
        await s.commit()
    b = (await book(client, guest, party)).json()
    assert (b["offer_paise"], b["credit_used_paise"]) == (10000, 20000)  # half of the 400 left
    assert (b["discount_paise"], b["ticket_paise"]) == (30000, 20000)
    async with SessionLocal() as s:
        assert (await s.scalars(select(Booking))).one().platform_credit_paise == 30000


# ---- the offer comes back when the booking dies unpaid ----


async def test_cancelling_or_expiring_an_unpaid_booking_gives_the_offer_back_exactly_once(
    client, admin
):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000, budget_paise=20000)
    a, b = await make_user(), await make_user()
    first = (await book(client, a, party)).json()
    await book(client, b, party)
    assert (await offer_row(o["id"])).used_paise == 10000
    r = await client.post(f"/api/v1/me/bookings/{first['id']}/cancel", headers=auth(a))
    assert r.status_code == 200
    row = await offer_row(o["id"])
    assert (row.used_paise, row.redemptions) == (5000, 1)
    assert await uses_of(o["id"], a) == 0
    async with SessionLocal() as s:  # releasing the same booking again changes nothing
        cancelled = await s.get(Booking, uuid.UUID(first["id"]))
        await promotions.release(s, cancelled)  # type: ignore[arg-type]
        await s.commit()
    assert (await offer_row(o["id"])).used_paise == 5000
    async with SessionLocal() as s:  # the other hold runs out
        await expire_due_holds(s, NOW + timedelta(minutes=11))
        await s.commit()
        await expire_due_holds(s, NOW + timedelta(minutes=12))
        await s.commit()
    row = await offer_row(o["id"])
    assert (row.used_paise, row.redemptions) == (0, 0)
    assert await uses_of(o["id"], b) == 0
    assert (await book(client, a, party)).json()["offer_paise"] == 5000  # a can use it again


async def test_a_guest_who_cancels_a_paid_booking_keeps_the_offer_spent(client, admin):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000)
    guest = await make_user()
    b = (await book(client, guest, party)).json()
    async with SessionLocal() as s:
        row = await s.get(Booking, uuid.UUID(b["id"]))
        row.status = BookingStatus.confirmed  # type: ignore[union-attr]
        s.add(Payment(
            booking_id=row.id, gateway="mock", gateway_order_id="o1", gateway_payment_id="p1",  # type: ignore[union-attr]
            status=PaymentStatus.captured, amount_paise=b["total_paise"],
        ))  # fmt: skip
        await s.commit()
    assert (
        await client.post(f"/api/v1/me/bookings/{b['id']}/cancel", headers=auth(guest))
    ).status_code == 200
    assert (await offer_row(o["id"])).used_paise == 5000


async def test_a_host_cancelling_a_paid_booking_gives_the_offer_back(client, admin):
    host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000)
    guest = await make_user()
    b = (await book(client, guest, party)).json()
    async with SessionLocal() as s:
        row = await s.get(Booking, uuid.UUID(b["id"]))
        row.status = BookingStatus.confirmed  # type: ignore[union-attr]
        s.add(Payment(
            booking_id=row.id, gateway="mock", gateway_order_id="o2", gateway_payment_id="p2",  # type: ignore[union-attr]
            status=PaymentStatus.captured, amount_paise=b["total_paise"],
        ))  # fmt: skip
        await s.commit()
    async with SessionLocal() as s:
        await bookings.cancel_booking(s, uuid.UUID(b["id"]), "host")
        await s.commit()
    assert (await offer_row(o["id"])).used_paise == 0 and await uses_of(o["id"], guest) == 0
    assert host.id


async def test_a_rejected_request_gives_the_offer_back(client, admin):
    _host, party = await setup()
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).booking_mode = BookingMode.request  # type: ignore[union-attr]
        await s.commit()
    o = await make_offer(client, admin, kind="flat", value=5000)
    guest = await make_user()
    r = await book(client, guest, party)
    assert r.status_code == 201 and r.json()["offer_paise"] == 5000
    assert (await offer_row(o["id"])).used_paise == 5000
    async with SessionLocal() as s:
        host_id = (await s.get(Party, party.id)).host_id  # type: ignore[union-attr]
        await bookings.reject_request(s, uuid.UUID(r.json()["id"]), host_id)
        await s.commit()
    assert (await offer_row(o["id"])).used_paise == 0


# ---- the host is made whole ----


async def test_the_host_is_topped_up_so_their_net_never_drops(client, admin):
    host, party = await setup()
    await make_offer(client, admin, kind="flat", value=10000)
    guest = await make_user()
    b = (await book(client, guest, party)).json()
    assert (b["ticket_paise"], b["offer_paise"]) == (40000, 10000)
    async with SessionLocal() as s:
        row = await s.get(Booking, uuid.UUID(b["id"]))
        row.status = BookingStatus.completed  # type: ignore[union-attr]
        row.commission_bps = 500  # type: ignore[union-attr]
        await s.commit()
        money = (await party_money(s, [party.id]))[party.id]
    without_offer = PRICE - PRICE * 500 // 10000  # 475 rupees
    assert money.net_paise == 40000 - 2000 + 10000  # 480: paid price less commission, plus our 100
    assert money.net_paise >= without_offer and money.topup_paise == 10000
    assert host.id


# ---- admin: trust boundary, permissions, audit ----


async def test_only_admins_touch_offers_but_anyone_may_read_the_live_ones(client, admin):
    user = await make_user()
    o = await make_offer(client, admin)
    body = {
        "title": "x" * 3, "kind": "flat", "value": 100,
        "starts_at": NOW.isoformat(), "ends_at": (NOW + timedelta(days=1)).isoformat(),
    }  # fmt: skip
    for method, url, kw in [
        ("get", "/api/v1/admin/offers", {}),
        ("post", "/api/v1/admin/offers", {"json": body}),
        ("patch", f"/api/v1/admin/offers/{o['id']}", {"json": {"value": 5}}),
        ("post", f"/api/v1/admin/offers/{o['id']}/pause", {}),
        ("post", f"/api/v1/admin/offers/{o['id']}/resume", {}),
        ("post", f"/api/v1/admin/offers/{o['id']}/end", {}),
        ("post", "/api/v1/admin/offers/preview",
         {"json": {"kind": "flat", "value": 1, "ticket_paise": 100}}),
    ]:  # fmt: skip
        assert (await getattr(client, method)(url, headers=auth(user), **kw)).status_code == 403, (
            url
        )
        assert (await getattr(client, method)(url, **kw)).status_code == 401, url
    assert (await client.get("/api/v1/offers/active")).status_code == 200


async def test_every_admin_change_writes_an_audit_row(client, admin):
    h = auth(admin)
    o = await make_offer(client, admin, kind="flat", value=5000)
    assert (
        await client.patch(f"/api/v1/admin/offers/{o['id']}", json={"title": "New name"}, headers=h)
    ).status_code == 200
    for step in ("pause", "resume", "end"):
        assert (
            await client.post(f"/api/v1/admin/offers/{o['id']}/{step}", headers=h)
        ).status_code == 200
    async with SessionLocal() as s:
        rows = (
            await s.scalars(
                select(AuditLog).where(AuditLog.target_id == o["id"]).order_by(AuditLog.created_at)
            )
        ).all()
    assert sorted(r.action for r in rows) == [
        "offer.create", "offer.end", "offer.pause", "offer.resume", "offer.update",
    ]  # fmt: skip
    assert all(r.actor_id == admin.id and r.target_type == "offer" for r in rows)


@pytest.mark.parametrize(
    "over,field",
    [
        ({"ends_at": (NOW - timedelta(hours=2)).isoformat()}, "ends_at"),  # before it starts
        ({"ends_at": (NOW + timedelta(days=61)).isoformat()}, "ends_at"),  # too long
        (
            {
                "starts_at": (NOW - timedelta(days=3)).isoformat(),
                "ends_at": (NOW - timedelta(days=2)).isoformat(),
            },
            "ends_at",
        ),  # already over
        ({"value": 101}, "value"),
        ({"value": 0}, "value"),
        ({"kind": "flat", "value": 200_001}, "value"),  # above the platform ceiling
        (
            {"kind": "flat", "value": 5000, "min_ticket_paise": 4000},
            "value",
        ),  # more than the ticket
        ({"max_discount_paise": 200_001}, "max_discount_paise"),
        ({"budget_paise": 0}, "budget_paise"),
        ({"budget_paise": -5}, "budget_paise"),
        ({"scope": "parties"}, "party_ids"),
        ({"scope": "hosts", "host_ids": [str(uuid.uuid4())]}, "host_ids"),
        ({"scope": "parties", "party_ids": [str(uuid.uuid4())]}, "party_ids"),
        ({"scope": "area", "area": "  "}, "area"),
        ({"per_user_limit": 0}, "per_user_limit"),
    ],
)
async def test_a_bad_offer_is_refused_at_the_door(client, admin, over, field):
    body = {
        "title": "Typo", "kind": "percent", "value": 20,
        "starts_at": (NOW - timedelta(hours=1)).isoformat(),
        "ends_at": (NOW + timedelta(days=1)).isoformat(), **over,
    }  # fmt: skip
    r = await client.post("/api/v1/admin/offers", json=body, headers=auth(admin))
    assert r.status_code == 422, r.text
    assert field in r.json()["fields"]
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(Offer)) == 0


async def test_editing_cannot_cut_the_budget_below_what_is_spent_and_changes_apply_to_new_bookings(
    client, admin
):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000, budget_paise=20000)
    await book(client, await make_user(), party)
    h = auth(admin)
    low = await client.patch(
        f"/api/v1/admin/offers/{o['id']}", json={"budget_paise": 4000}, headers=h
    )
    assert low.status_code == 422 and "budget_paise" in low.json()["fields"]
    ok = await client.patch(
        f"/api/v1/admin/offers/{o['id']}", json={"value": 2000, "budget_paise": None}, headers=h
    )
    assert ok.status_code == 200 and ok.json()["budget_paise"] is None
    assert (await quote(client, await make_user(), party)).json()["offer_paise"] == 2000


async def test_the_preview_shows_the_discount_and_the_platform_ceiling(client, admin):
    h = auth(admin)
    r = await client.post("/api/v1/admin/offers/preview", headers=h, json={
        "kind": "percent", "value": 20, "max_discount_paise": 10000, "ticket_paise": 80000,
    })  # fmt: skip
    assert r.json() == {
        "headline": "20% OFF up to ₹100", "applies": True, "discount_paise": 10000,
        "price_after_paise": 70000, "capped_by_platform": False, "platform_ceiling_paise": 200000,
    }  # fmt: skip
    below = await client.post("/api/v1/admin/offers/preview", headers=h, json={
        "kind": "flat", "value": 5000, "min_ticket_paise": 60000, "ticket_paise": 50000,
    })  # fmt: skip
    assert below.json()["applies"] is False and below.json()["discount_paise"] == 0
    big = await client.post("/api/v1/admin/offers/preview", headers=h, json={
        "kind": "percent", "value": 100, "ticket_paise": 1_000_000,
    })  # fmt: skip
    assert big.json()["discount_paise"] == 200_000 and big.json()["capped_by_platform"] is True


async def test_the_admin_list_reports_spend_savings_and_the_bookings_it_influenced(client, admin):
    _host, party = await setup()
    o = await make_offer(client, admin, kind="flat", value=5000, budget_paise=50000)
    paid = (await book(client, await make_user(), party)).json()
    await book(client, await make_user(), party)  # still waiting to pay
    async with SessionLocal() as s:
        (await s.get(Booking, uuid.UUID(paid["id"]))).status = BookingStatus.confirmed  # type: ignore[union-attr]
        await s.commit()
    rows = (await client.get("/api/v1/admin/offers", headers=auth(admin))).json()
    assert len(rows) == 1 and rows[0]["id"] == o["id"] and rows[0]["state"] == "live"
    assert rows[0]["stats"] == {
        "redemptions": 2, "used_paise": 10000, "budget_paise": 50000, "bookings": 1,
        "savings_paise": 5000, "gross_paise": 45000 + 2250,
    }  # fmt: skip


async def test_an_admin_can_pick_hosts_by_username(client, admin):
    host, party = await setup()
    async with SessionLocal() as s:
        from app.models.profile import Profile

        username = (await s.get(Profile, host.id)).username  # type: ignore[union-attr]
    o = await make_offer(client, admin, kind="flat", value=1000, scope="hosts",
                         host_usernames=[f"@{username.upper()}"])  # fmt: skip
    assert o["host_ids"] == [str(host.id)] and o["host_usernames"] == [username]
    assert (await quote(client, await make_user(), party)).json()["offer_paise"] == 1000
    r = await client.post("/api/v1/admin/offers", headers=auth(admin), json={
        "title": "Nobody", "kind": "flat", "value": 100, "scope": "hosts",
        "host_usernames": ["no_such_host"],
        "starts_at": NOW.isoformat(), "ends_at": (NOW + timedelta(days=1)).isoformat(),
    })  # fmt: skip
    assert r.status_code == 422 and "host_usernames" in r.json()["fields"]
