import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingMode, BookingStatus, PartyStatus, ProfileStatus, Role
from app.models.party import Party, TicketTier
from app.models.profile import Profile
from app.models.promo import CreditEntry, PromoCode
from app.services import bookings, promotions
from app.services.bookings import expire_due_holds
from app.services.payouts import party_money

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
PRICE = 50000  # 500 rupees; the guest fee and the commission are both 5% by default


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def tier_of(party):
    async with SessionLocal() as s:
        return (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()


async def code_row(code):
    async with SessionLocal() as s:
        return (await s.scalars(select(PromoCode).where(PromoCode.code == code))).one()


async def make_code(client, host, code="PARTY20", **body):
    body = {"code": code, "kind": "percent", "value": 20, **body}
    r = await client.post("/api/v1/host/promo-codes", json=body, headers=auth(host))
    assert r.status_code == 201, r.text
    return r.json()


async def book(client, guest, party, code=None, quantity=1):
    tier = await tier_of(party)
    return await client.post(
        "/api/v1/bookings",
        json={"tier_id": str(tier.id), "quantity": quantity, "promo_code": code},
        headers=auth(guest),
    )


async def setup(**kw):
    host = await make_user(is_host=True)
    party = await make_party(
        host, start_at=NOW + timedelta(days=5), tiers=[("Regular", PRICE, 20, 0)], **kw
    )
    return host, party


# ---- a host's code ----


async def test_a_percent_code_lowers_the_ticket_and_the_fee_follows(client):
    host, party = await setup()
    await make_code(client, host)
    guest = await make_user()
    tier = await tier_of(party)
    q = await client.post(
        "/api/v1/bookings/quote",
        json={"tier_id": str(tier.id), "quantity": 2, "promo_code": " party20 "},
        headers=auth(guest),
    )
    assert q.status_code == 200, q.text
    assert q.json() == {
        "list_paise": 100000, "promo_paise": 20000, "credit_paise": 0,
        "ticket_paise": 80000, "fee_paise": 4000, "total_paise": 84000, "code": "PARTY20",
        "offer_paise": 0, "offer_title": None, "offer_message": None,
        "original_total_paise": 105000,
    }  # fmt: skip
    r = await book(client, guest, party, "party20", quantity=2)
    assert r.status_code == 201, r.text
    b = r.json()
    assert (b["ticket_paise"], b["fee_paise"], b["total_paise"], b["discount_paise"]) == (
        80000, 4000, 84000, 20000,
    )  # fmt: skip
    assert (await code_row("PARTY20")).used == 1
    # the quote did not use the code up, only the booking did
    async with SessionLocal() as s:
        row = (await s.scalars(select(Booking))).one()
        assert row.platform_credit_paise == 0  # the host pays for their own code


async def test_a_flat_code_cannot_take_a_ticket_below_zero(client):
    host, party = await setup()
    await make_code(client, host, "BIGOFF", kind="flat", value=900000)
    r = await book(client, await make_user(), party, "BIGOFF")
    assert r.status_code == 201
    assert (r.json()["ticket_paise"], r.json()["total_paise"]) == (0, 0)
    assert r.json()["status"] == "confirmed"  # a free ticket needs no payment


@pytest.mark.parametrize(
    "setup_fn,message",
    [
        ("expired", "expired"),
        ("off", "not valid"),
        ("other_host", "not valid"),
        ("other_party", "not valid"),
        ("nonsense", "not valid"),
    ],
)
async def test_a_code_that_does_not_fit_is_refused(client, setup_fn, message):
    host, party = await setup()
    other_host, other_party = await setup()
    code = "PARTY20"
    if setup_fn == "expired":
        await make_code(client, host, expires_at=(NOW - timedelta(hours=1)).isoformat())
    elif setup_fn == "off":
        row = await make_code(client, host)
        r = await client.patch(
            f"/api/v1/host/promo-codes/{row['id']}", json={"active": False}, headers=auth(host)
        )
        assert r.status_code == 200
    elif setup_fn == "other_host":
        await make_code(client, other_host)  # another host's code on this host's party
    elif setup_fn == "other_party":
        await make_code(client, host, party_id=str((await setup_for(host)).id))
    else:
        code = "NOSUCHCODE"
    r = await book(client, await make_user(), party, code)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_promo" and message in r.json()["message"]
    async with SessionLocal() as s:  # nothing was booked and nothing was used
        assert await s.scalar(select(func.count()).select_from(Booking)) == 0


async def setup_for(host):
    return await make_party(host, start_at=NOW + timedelta(days=6))


async def test_a_code_is_used_once_per_guest_and_up_to_its_limit(client):
    host, party = await setup()
    await make_code(client, host, max_uses=2)
    ann, ben, cy = await make_user(), await make_user(), await make_user()
    assert (await book(client, ann, party, "PARTY20")).status_code == 201
    again = await client.post(  # a second go by the same guest
        "/api/v1/bookings/quote",
        json={"tier_id": str((await tier_of(party)).id), "promo_code": "PARTY20"},
        headers=auth(ann),
    )
    assert again.status_code == 422 and "already used" in again.json()["message"]
    assert (await book(client, ben, party, "PARTY20")).status_code == 201
    third = await book(client, cy, party, "PARTY20")
    assert third.status_code == 422 and "fully used" in third.json()["message"]


async def test_the_last_use_goes_to_exactly_one_of_many_simultaneous_guests(client):
    host, party = await setup()
    await make_code(client, host, max_uses=1)
    guests = [await make_user() for _ in range(6)]
    results = await asyncio.gather(*(book(client, g, party, "PARTY20") for g in guests))
    assert sorted(r.status_code for r in results).count(201) == 1
    assert (await code_row("PARTY20")).used == 1
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(Booking)) == 1


async def test_a_first_booking_code_is_refused_to_someone_who_has_been_to_a_party(client):
    host, party = await setup()
    await make_code(client, host, first_booking_only=True)
    regular = await make_user()
    await make_booking(await setup_for(host), regular, status=BookingStatus.completed)
    assert (await book(client, regular, party, "PARTY20")).status_code == 422
    assert (await book(client, await make_user(), party, "PARTY20")).status_code == 201


async def test_guessing_codes_is_rate_limited(client):
    _host, party = await setup()
    guest = await make_user()
    tier = await tier_of(party)
    codes = [
        await client.post(
            "/api/v1/bookings/quote",
            json={"tier_id": str(tier.id), "promo_code": f"GUESS{i}"},
            headers=auth(guest),
        )
        for i in range(45)
    ]
    assert codes[0].status_code == 422 and codes[-1].status_code == 429


# ---- the use comes back when the booking dies unpaid ----


async def test_an_unpaid_booking_that_expires_or_is_cancelled_frees_the_code(client):
    host, party = await setup()
    await make_code(client, host, max_uses=2)
    a, b = await make_user(), await make_user()
    first = (await book(client, a, party, "PARTY20")).json()
    second = (await book(client, b, party, "PARTY20")).json()
    assert (await code_row("PARTY20")).used == 2
    r = await client.post(f"/api/v1/me/bookings/{first['id']}/cancel", headers=auth(a))
    assert r.status_code == 200
    assert (await code_row("PARTY20")).used == 1
    async with SessionLocal() as s:  # the other hold runs out
        await expire_due_holds(s, NOW + timedelta(minutes=11))
        await s.commit()
    assert (await code_row("PARTY20")).used == 0
    assert (await book(client, a, party, "PARTY20")).status_code == 201  # a can use it again
    assert second["status"] == "pending_payment"


async def test_a_rejected_request_frees_the_code():
    host, party = await setup()
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).booking_mode = BookingMode.request  # type: ignore[union-attr]
        await s.commit()
    guest = await make_user()
    async with SessionLocal() as s:
        s.add(PromoCode(code="REQ10", host_id=host.id, kind="percent", value=10, used=0))
        await s.commit()
    tier = await tier_of(party)
    async with SessionLocal() as s:
        b = await bookings.create_booking(s, guest.id, tier.id, 1, None, "REQ10")
        await s.commit()
        booking_id = b.id
    assert (await code_row("REQ10")).used == 1
    async with SessionLocal() as s:
        await bookings.reject_request(s, booking_id, host.id)
        await s.commit()
    assert (await code_row("REQ10")).used == 0


# ---- platform codes: we pay, the host still earns the full price ----


async def test_a_platform_code_is_topped_up_to_the_host_at_payout(client):
    host, party = await setup()
    admin = await make_user(role=Role.admin)
    r = await client.post(
        "/api/v1/admin/promo-codes",
        json={"code": "WELCOME100", "kind": "flat", "value": 10000},
        headers=auth(admin),
    )
    assert r.status_code == 201 and r.json()["platform_funded"] is True
    guest = await make_user()
    b = (await book(client, guest, party, "WELCOME100")).json()
    assert (b["ticket_paise"], b["discount_paise"]) == (40000, 10000)
    async with SessionLocal() as s:
        row = await s.get(Booking, __import__("uuid").UUID(b["id"]))
        assert row.platform_credit_paise == 10000  # type: ignore[union-attr]
        row.status = BookingStatus.completed  # type: ignore[union-attr]
        row.commission_bps = 500  # type: ignore[union-attr]
        await s.commit()
        money = (await party_money(s, [party.id]))[party.id]
    # the host sees the 400 rupees paid, minus 5% commission on that, plus our 100 rupees
    assert money.net_paise == 40000 - 2000 + 10000


async def test_only_admins_make_platform_codes_and_hosts_cannot_touch_each_others(client):
    host, _ = await setup()
    other = await make_user(is_host=True)
    r = await client.post(
        "/api/v1/admin/promo-codes",
        json={"code": "MINE", "kind": "flat", "value": 100},
        headers=auth(host),
    )
    assert r.status_code == 403
    row = await make_code(client, host)
    r = await client.patch(
        f"/api/v1/host/promo-codes/{row['id']}", json={"active": False}, headers=auth(other)
    )
    assert r.status_code == 404
    dup = await client.post(
        "/api/v1/host/promo-codes", json={"code": "party20", "kind": "flat", "value": 100},
        headers=auth(other),
    )  # fmt: skip
    assert dup.status_code == 409  # codes are unique whatever the case


async def test_a_code_cannot_point_at_someone_elses_party(client):
    host, _ = await setup()
    _other, theirs = await setup()
    r = await client.post(
        "/api/v1/host/promo-codes",
        json={"code": "STEAL", "kind": "flat", "value": 100, "party_id": str(theirs.id)},
        headers=auth(host),
    )
    assert r.status_code == 404


# ---- wallet credit ----


async def give_credit(user, paise):
    async with SessionLocal() as s:
        (await s.get(Profile, user.id)).credit_paise = paise  # type: ignore[union-attr]
        await s.commit()


async def balance(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).credit_paise  # type: ignore[union-attr]


async def test_credit_pays_at_most_half_the_ticket_and_comes_back_when_unpaid(client):
    host, party = await setup()
    guest = await make_user()
    await give_credit(guest, 100000)  # more than the ticket
    r = await book(client, guest, party)
    assert r.status_code == 201
    b = r.json()
    assert (b["credit_used_paise"], b["ticket_paise"]) == (25000, 25000)  # half of 500 rupees
    assert await balance(guest) == 75000
    async with SessionLocal() as s:
        entry = (await s.scalars(select(CreditEntry))).one()
        assert entry.delta_paise == -25000
    await client.post(f"/api/v1/me/bookings/{b['id']}/cancel", headers=auth(guest))
    assert await balance(guest) == 100000  # nothing was paid, so all of it is back


async def test_credit_comes_back_when_the_host_cancels_a_paid_booking(client):
    host, party = await setup()
    guest = await make_user()
    await give_credit(guest, 10000)
    b = (await book(client, guest, party)).json()
    assert b["credit_used_paise"] == 10000
    from app.models.enums import PaymentStatus
    from app.models.payment import Payment

    async with SessionLocal() as s:  # the guest paid the rest
        row = await s.get(Booking, __import__("uuid").UUID(b["id"]))
        row.status = BookingStatus.confirmed  # type: ignore[union-attr]
        s.add(
            Payment(
                booking_id=row.id, gateway="mock", gateway_order_id="o1", gateway_payment_id="p1",  # type: ignore[union-attr]
                status=PaymentStatus.captured, amount_paise=b["total_paise"],
            )
        )  # fmt: skip
        await s.commit()
    async with SessionLocal() as s:
        await bookings.cancel_booking(s, __import__("uuid").UUID(b["id"]), "host")
        await s.commit()
    assert await balance(guest) == 10000


async def test_a_guest_who_cancels_a_paid_booking_does_not_get_the_credit_back(client):
    host, party = await setup()
    guest = await make_user()
    await give_credit(guest, 10000)
    b = (await book(client, guest, party)).json()
    from app.models.enums import PaymentStatus
    from app.models.payment import Payment

    async with SessionLocal() as s:
        row = await s.get(Booking, __import__("uuid").UUID(b["id"]))
        row.status = BookingStatus.confirmed  # type: ignore[union-attr]
        s.add(
            Payment(
                booking_id=row.id, gateway="mock", gateway_order_id="o2", gateway_payment_id="p2",  # type: ignore[union-attr]
                status=PaymentStatus.captured, amount_paise=b["total_paise"],
            )
        )  # fmt: skip
        await s.commit()
    r = await client.post(f"/api/v1/me/bookings/{b['id']}/cancel", headers=auth(guest))
    assert r.status_code == 200
    assert await balance(guest) == 0


async def test_two_bookings_cannot_spend_the_same_credit_twice(client):
    host, party = await setup()
    other_party = await setup_for(host)
    guest = await make_user()
    await give_credit(guest, 10000)
    t1, t2 = await tier_of(party), await tier_of(other_party)

    async def go(tier):
        async with SessionLocal() as s:
            try:
                await bookings.create_booking(s, guest.id, tier.id, 1)
                await s.commit()
                return True
            except Exception:
                await s.rollback()
                return False

    await asyncio.gather(go(t1), go(t2))
    assert await balance(guest) >= 0  # the database check also refuses a negative wallet
    async with SessionLocal() as s:
        spent = await s.scalar(select(func.sum(Booking.credit_used_paise)))
    assert spent + await balance(guest) == 10000  # every rupee is somewhere


# ---- referrals ----


async def wallet(client, user):
    r = await client.get("/api/v1/me/wallet", headers=auth(user))
    assert r.status_code == 200, r.text
    return r.json()


async def sign_up(client, n, referral=None):
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"friend{n}@example.com", "password": "password123", "username": f"friend{n}",
            "full_name": "Friend", "dob": "1998-01-01", "accepted_terms": True,
            "referral_code": referral,
        },
    )  # fmt: skip
    assert r.status_code in (200, 201), r.text
    async with SessionLocal() as s:
        return (await s.scalars(select(Profile).where(Profile.username == f"friend{n}"))).one()


async def attend(friend_id, host, price=50000, completed=True):
    party = await make_party(
        host, status=PartyStatus.completed if completed else PartyStatus.live,
        start_at=NOW - timedelta(days=2), end_at=NOW - timedelta(days=2) + timedelta(hours=4),
        tiers=[("Regular", price, 20, 0)],
    )  # fmt: skip
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()
        s.add(
            Booking(
                party_id=party.id, tier_id=tier.id, guest_id=friend_id, quantity=1,
                amount_paise=price, fee_paise=0, status=BookingStatus.completed,
                checked_in_at=NOW - timedelta(days=2),
            )
        )  # fmt: skip
        await s.commit()
    return party


async def reward():
    async with SessionLocal() as s:
        n = await promotions.reward_referrals(s, NOW)
        await s.commit()
        return n


async def test_each_person_has_a_referral_code_and_a_friend_can_sign_up_with_it(client):
    me = await make_user()
    code = (await wallet(client, me))["referral_code"]
    assert len(code) == 8 and (await wallet(client, me))["referral_code"] == code  # stable
    friend = await sign_up(client, 1, referral=code.lower())
    assert friend.referred_by == me.id
    stranger = await sign_up(client, 2, referral="NOSUCHCODE")  # never blocks sign-up
    assert stranger.referred_by is None
    w = await wallet(client, me)
    assert (w["invited"], w["rewarded"], w["balance_paise"]) == (1, 0, 0)


async def test_both_are_rewarded_once_the_friend_has_been_to_a_paid_party(client):
    me = await make_user()
    code = (await wallet(client, me))["referral_code"]
    friend = await sign_up(client, 1, referral=code)
    host = await make_user(is_host=True)
    await attend(friend.user_id, host, completed=False)  # a party still going: no reward yet
    assert await reward() == 0
    await attend(friend.user_id, host)
    assert await reward() == 1
    assert await reward() == 0  # never twice
    assert await balance(me) == 10000
    async with SessionLocal() as s:
        assert (await s.get(Profile, friend.user_id)).credit_paise == 10000  # type: ignore[union-attr]
    assert (await wallet(client, me))["rewarded"] == 1


async def test_no_reward_for_a_cheap_ticket_or_when_the_host_is_one_of_the_two(client):
    me = await make_user(is_host=True)
    code = (await wallet(client, me))["referral_code"]
    friend = await sign_up(client, 1, referral=code)
    await attend(friend.user_id, me)  # the inviter hosted it: self-dealing
    assert await reward() == 0
    friend2 = await sign_up(client, 2, referral=code)
    await attend(friend2.user_id, await make_user(is_host=True), price=5000)  # under the minimum
    assert await reward() == 0
    assert await balance(me) == 0


async def test_an_inviter_is_rewarded_only_so_many_times(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "referral_max_rewards", 2)
    me = await make_user()
    code = (await wallet(client, me))["referral_code"]
    host = await make_user(is_host=True)
    for n in range(4):
        friend = await sign_up(client, n, referral=code)
        await attend(friend.user_id, host)
    assert await reward() == 2
    assert await balance(me) == 20000


async def test_people_who_can_never_be_paid_do_not_block_everyone_else(client, monkeypatch):
    """Regression: friends of a capped or suspended inviter stayed first in the batch forever."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "referral_max_rewards", 1)
    monkeypatch.setattr(promotions, "REFERRAL_BATCH", 1)
    host = await make_user(is_host=True)
    capped, banned, fine = await make_user(), await make_user(), await make_user()
    friends = []
    for n, inviter in enumerate((capped, capped, banned, fine)):
        friend = await sign_up(client, n, referral=(await wallet(client, inviter))["referral_code"])
        await attend(friend.user_id, host)  # in this order, so the blocked ones are oldest
        friends.append(friend)
    async with SessionLocal() as s:
        (await s.get(Profile, banned.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        await s.commit()
    assert [await reward() for _ in range(3)] == [1, 1, 0]
    assert [await balance(u) for u in (capped, banned, fine)] == [10000, 0, 10000]
