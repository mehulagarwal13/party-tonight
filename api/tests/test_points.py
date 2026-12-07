import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    CreditReason,
    PartyStatus,
    PaymentStatus,
    ProfileStatus,
    Role,
)
from app.models.payment import Payment
from app.models.points import PointEntry, PointReason, PointsAccount
from app.models.profile import Profile
from app.models.promo import CreditEntry
from app.models.review import Review
from app.services import point_goals as goals
from app.services import points
from app.workers import points as job

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)  # a Wednesday
DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def run_job():
    await job.run()


async def entries(user, reason=None):
    async with SessionLocal() as s:
        q = select(PointEntry).where(PointEntry.user_id == user.id)
        if reason:
            q = q.where(PointEntry.reason == reason)
        return list((await s.scalars(q)).all())


async def balance(user):
    async with SessionLocal() as s:
        acct = await s.get(PointsAccount, user.id)
        return (acct.balance, acct.lifetime) if acct else (0, 0)


async def credit(user):
    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).credit_paise  # type: ignore[union-attr]


async def grant(user, pts, *, at=NOW, reason=PointReason.attended, ref=None):
    """Put points on a person the way the job does (through add_entry)."""
    import uuid

    async with SessionLocal() as s:
        await points.add_entry(s, user.id, pts, reason, ref or uuid.uuid4(), at)
        await s.commit()


async def party_with(
    host, guests, *, price=50000, status=PartyStatus.completed, checked_in=True, ended=None
):
    end = ended or NOW - DAY
    party = await make_party(
        host, status=status, start_at=end - timedelta(hours=4), end_at=end,
        tiers=[("Regular", price, 20, 0)],
    )  # fmt: skip
    for g in guests:
        await make_booking(
            party, g, status=BookingStatus.completed,
            checked_in_at=end - timedelta(hours=1) if checked_in else None,
        )  # fmt: skip
    return party


async def people(n):
    return [await make_user() for _ in range(n)]


# ---- guests ----


async def test_a_checked_in_guest_earns_20_and_a_first_party_bonus_once(client):
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, [guest])
    await run_job()
    assert await balance(guest) == (30, 30)
    await party_with(host, [guest])  # a second party: no second first-party bonus
    await run_job()
    assert await balance(guest) == (70, 70)  # 20 + the "two nights out" quest bonus of 20
    assert len(await entries(guest, PointReason.first_attended)) == 1


async def test_running_the_job_twice_or_at_once_pays_nothing_twice(client):
    host, guests = await make_user(is_host=True), await people(3)
    await party_with(host, guests)
    await asyncio.gather(run_job(), run_job())
    await run_job()
    assert await balance(guests[0]) == (30, 30)
    assert await balance(host) == (95, 95)  # 50 + 3 x 5 + the host quest bonus of 30
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(PointEntry)) == 3 * 2 + 3
        assert await s.scalar(select(func.sum(PointsAccount.balance))) == 3 * 30 + 95


async def test_no_points_without_a_check_in_or_for_a_party_that_did_not_finish(client):
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, [guest], checked_in=False)  # a no-show
    await party_with(host, [guest], status=PartyStatus.cancelled)
    await party_with(host, [guest], status=PartyStatus.live)
    await party_with(host, [host])  # the host is never their own guest
    await run_job()
    assert await balance(guest) == (0, 0)
    assert await balance(host) == (0, 0)


async def test_a_booking_refunded_in_full_earns_nothing_but_a_part_refund_does(client):
    host, full, part = await make_user(is_host=True), await make_user(), await make_user()
    party = await party_with(host, [full, part])
    async with SessionLocal() as s:
        for guest, status in (
            (full, PaymentStatus.refunded),
            (part, PaymentStatus.partially_refunded),
        ):
            b = (
                await s.scalars(
                    select(Booking).where(
                        Booking.party_id == party.id, Booking.guest_id == guest.id
                    )
                )
            ).one()
            s.add(
                Payment(
                    booking_id=b.id, gateway="mock", gateway_order_id=f"o_{guest.id}",
                    status=status, amount_paise=b.amount_paise,
                )
            )  # fmt: skip
        await s.commit()
    await run_job()
    assert await balance(full) == (0, 0)
    assert await balance(part) == (30, 30)


async def test_a_party_taken_down_by_an_admin_gives_the_host_nothing(client):
    admin = await make_user(role=Role.admin)
    host, guest = await make_user(is_host=True), await make_user()
    party = await make_party(host, status=PartyStatus.live, start_at=NOW + DAY)
    await make_booking(party, guest, status=BookingStatus.confirmed)
    r = await client.post(
        f"/api/v1/admin/parties/{party.id}/takedown",
        json={"reason": "fake listing"}, headers=auth(admin),
    )  # fmt: skip
    assert r.status_code == 200, r.text
    await run_job()
    assert await balance(host) == (0, 0) and await balance(guest) == (0, 0)


# ---- hosts ----


async def test_a_host_earns_50_for_three_paying_guests_and_5_each_up_to_20(client):
    host = await make_user(is_host=True)
    await party_with(host, await people(3))
    await party_with(host, await people(6))  # the per-guest part is capped at 20
    await party_with(host, await people(2))  # too few for the 50
    await run_job()
    assert await balance(host) == (175, 175)  # 65 + 70 + 10 + the host quest bonus of 30


async def test_free_tickets_earn_a_host_nothing(client):
    host = await make_user(is_host=True)
    await party_with(host, await people(5), price=0)
    await run_job()
    assert await balance(host) == (0, 0)


# ---- referrals ----


async def test_a_referral_pays_100_and_25_once_when_its_reward_has_fired(client):
    me, friend = await make_user(), await make_user()
    async with SessionLocal() as s:
        p = await s.get(Profile, friend.id)
        p.referred_by = me.id  # type: ignore[union-attr]
        await s.commit()
    await run_job()
    assert await balance(me) == (0, 0)  # the reward has not fired yet
    async with SessionLocal() as s:
        p = await s.get(Profile, friend.id)
        p.referral_rewarded_at = NOW - DAY  # type: ignore[union-attr]
        await s.commit()
    await run_job()
    await run_job()
    assert await balance(me) == (140, 140)  # 100 + the "bring a friend" quest bonus of 40
    assert await balance(friend) == (25, 25)


# ---- reviews ----


async def write_reviews(author, n, when):
    party = await make_party(await make_user(is_host=True), status=PartyStatus.completed)
    async with SessionLocal() as s:
        for i in range(n):
            subject = await make_user()
            s.add(
                Review(
                    party_id=party.id, author_id=author.id, subject_id=subject.id,
                    role="guest_to_host", stars=5, text="", created_at=when + timedelta(minutes=i),
                )
            )  # fmt: skip
        await s.commit()


async def test_five_reviews_a_month_earn_points_and_the_rest_do_not(client):
    me = await make_user()
    await write_reviews(me, 7, NOW - DAY)
    await asyncio.gather(run_job(), run_job())  # the cap holds even with two jobs at once
    assert await balance(me) == (40, 40)  # 5 x 5, and the "say something nice" bonus of 15
    await write_reviews(me, 1, NOW)  # the eighth of the month, still none
    await run_job()
    assert await balance(me) == (40, 40)


async def test_the_review_cap_is_per_calendar_month(client, freeze_time):
    me = await make_user()
    await write_reviews(me, 5, datetime(2026, 11, 29, 12, tzinfo=UTC))  # November
    await write_reviews(me, 5, datetime(2026, 12, 1, 12, tzinfo=UTC))  # December
    await run_job()
    assert await balance(me) == (80, 80)  # 25 + 15 in each month


# ---- levels ----


def test_tiers_come_from_lifetime_points():
    at = (0, 49, 50, 99, 100, 199, 200, 399, 400, 799, 800, 1499, 1500, 2999, 3000, 99999)
    assert [points.level_info(n)[0].key for n in at] == [
        "wallflower", "wallflower", "plus_one", "plus_one", "butterfly", "butterfly", "regular",
        "regular", "insider", "insider", "main_character", "main_character", "headliner",
        "headliner", "legend", "legend",
    ]  # fmt: skip
    assert [t.min_points for t in points.TIERS] == [0, 50, 100, 200, 400, 800, 1500, 3000]
    assert {t.rarity for t in points.TIERS} == {"common", "uncommon", "rare", "epic", "legendary"}
    assert points.level_info(3000)[1] is None
    assert points.level_info(50)[1].name == "social butterfly"  # type: ignore[union-attr]


async def test_my_points_shows_balance_tier_progress_history_and_ranks(client):
    me, other = await make_user(), await make_user()
    await grant(me, 150)
    await grant(other, 40)
    r = await client.get("/api/v1/me/points", headers=auth(me))
    assert r.status_code == 200, r.text
    b = r.json()
    assert (b["balance"], b["lifetime"], b["level"]["key"]) == (150, 150, "butterfly")
    assert (b["next_level"]["key"], b["points_to_next"], b["progress_pct"]) == ("regular", 50, 50)
    assert (b["rank_all"], b["rank_hosts"], b["rank_guests"]) == (1, None, 1)
    assert b["history"][0]["label"] == "went to a party" and len(b["earn_more"]) >= 5
    assert b["redeem"]["available"] == 150
    assert [t["key"] for t in b["tiers"]][0] == "wallflower" and len(b["tiers"]) == 8
    assert b["streak"]["weeks"] == 1 and len(b["quests"]) == 4  # the grant counts as a party


# ---- redeeming ----


async def redeem(client, user, pts):
    return await client.post("/api/v1/me/points/redeem", json={"points": pts}, headers=auth(user))


async def test_redeeming_turns_10_points_into_a_rupee_of_wallet_credit(client):
    me = await make_user(verified=True)
    await grant(me, 450)
    r = await redeem(client, me, 300)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "points_spent": 300, "credit_added_paise": 3000, "balance": 150,
        "credit_balance_paise": 3000,
    }  # fmt: skip
    assert await balance(me) == (150, 450)  # spending never lowers the level
    assert await credit(me) == 3000
    async with SessionLocal() as s:
        e = (await s.scalars(select(CreditEntry).where(CreditEntry.user_id == me.id))).one()
        assert (e.delta_paise, e.reason) == (3000, CreditReason.points_redeemed)
    b = (await client.get("/api/v1/me/points", headers=auth(me))).json()
    assert b["level"]["key"] == "insider"
    assert "turned into wallet credit" in [h["label"] for h in b["history"]]


async def test_redeeming_refuses_too_few_odd_or_unowned_points(client):
    me = await make_user(verified=True)
    await grant(me, 150)
    assert (await redeem(client, me, 90)).status_code == 422  # under the minimum
    assert (await redeem(client, me, 105)).status_code == 422  # not in tens
    r = await redeem(client, me, 200)
    assert (r.status_code, r.json()["code"]) == (409, "not_enough_points")
    assert (
        await redeem(client, await make_user(verified=True), 100)
    ).status_code == 409  # never earned any
    assert await balance(me) == (150, 150) and await credit(me) == 0


async def test_at_most_500_rupees_a_month_and_it_resets_next_month(client, freeze_time):
    me = await make_user(verified=True)
    await grant(me, 9000)
    assert (await redeem(client, me, 5000)).status_code == 200  # Rs 500: the whole month
    r = await redeem(client, me, 100)
    assert (r.status_code, r.json()["code"]) == (409, "monthly_limit")
    assert await balance(me) == (4000, 9000) and await credit(me) == 50000  # refusal undone
    b = (await client.get("/api/v1/me/points", headers=auth(me))).json()
    assert b["redeem"]["available"] == 0 and b["redeem"]["redeemed_this_month"] == 5000
    freeze_time(datetime(2027, 1, 2, 12, tzinfo=UTC))
    assert (await redeem(client, me, 4000)).status_code == 200


async def test_two_redeems_at_once_cannot_spend_the_same_points(client):
    me = await make_user(verified=True)
    await grant(me, 150)
    a, b = await asyncio.gather(redeem(client, me, 100), redeem(client, me, 100))
    assert sorted((a.status_code, b.status_code)) == [200, 409]
    assert await balance(me) == (50, 150) and await credit(me) == 1000


async def test_two_redeems_at_once_cannot_beat_the_monthly_limit(client):
    me = await make_user(verified=True)
    await grant(me, 9000)
    a, b = await asyncio.gather(redeem(client, me, 3000), redeem(client, me, 3000))
    assert sorted((a.status_code, b.status_code)) == [200, 409]
    assert await credit(me) == 30000 and await balance(me) == (6000, 9000)


# ---- the leaderboard ----


async def board(client, *, user=None, **params):
    r = await client.get("/api/v1/leaderboard", params=params, headers=auth(user) if user else {})
    assert r.status_code == 200, r.text
    return r.json()


async def test_the_board_is_public_ranked_and_shows_nothing_private(client):
    a, b = await make_user(full_name="Anita Secret"), await make_user(full_name="Bala Secret")
    await grant(a, 20)
    await grant(b, 50)
    out = await board(client, period="all")
    async with SessionLocal() as s:
        names = [(await s.get(Profile, u.id)).username for u in (b, a)]  # type: ignore[union-attr]
    assert [(r["rank"], r["username"], r["points"]) for r in out["entries"]] == [
        (1, names[0], 50), (2, names[1], 20),
    ]  # fmt: skip
    assert out["me"] is None and out["around"] == []
    assert set(out["entries"][0]) == {
        "rank", "username", "photo_url", "city", "level", "points", "is_me",
    }  # fmt: skip
    assert "Secret" not in str(out) and "@example.com" not in str(out)


async def test_ties_go_to_whoever_got_there_first(client):
    early, late = await make_user(), await make_user()
    await grant(late, 40, at=NOW - timedelta(hours=1))
    await grant(early, 40, at=NOW - timedelta(hours=3))
    names = [r["username"] for r in (await board(client, period="all"))["entries"]]
    async with SessionLocal() as s:
        want = [
            (await s.get(Profile, u.id)).username  # type: ignore[union-attr]
            for u in (early, late)
        ]
    assert names == want


async def test_hidden_suspended_and_deleted_people_never_appear(client):
    shown, hidden, banned, gone = [await make_user() for _ in range(4)]
    for u in (hidden, banned, gone):
        await grant(u, 30)
    await grant(shown, 40)
    r = await client.put(
        "/api/v1/me/points/visibility", json={"hidden": True}, headers=auth(hidden)
    )
    assert r.json() == {"hidden": True}
    async with SessionLocal() as s:
        (await s.get(Profile, banned.id)).status = ProfileStatus.suspended  # type: ignore[union-attr]
        (await s.get(Profile, gone.id)).status = ProfileStatus.deleted  # type: ignore[union-attr]
        await s.commit()
    out = await board(client, user=shown, period="all")
    assert len(out["entries"]) == 1 and out["entries"][0]["is_me"]
    mine = await board(client, user=hidden, period="all")  # they still see where they would be
    assert len(mine["entries"]) == 1 and mine["me"]["rank"] == 2
    assert (
        await client.put(
            "/api/v1/me/points/visibility", json={"hidden": False}, headers=auth(hidden)
        )
    ).json() == {"hidden": False}
    assert len((await board(client, period="all"))["entries"]) == 2


async def test_hosts_and_guests_boards_count_only_their_own_points(client):
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, [guest, *await people(2)])
    await run_job()
    hosts = await board(client, scope="hosts", period="all")
    assert [r["points"] for r in hosts["entries"]] == [65]
    guests = await board(client, scope="guests", period="all")
    assert [r["points"] for r in guests["entries"]] == [30, 30, 30]
    assert len((await board(client, scope="all", period="all"))["entries"]) == 4


async def test_week_and_month_windows_turn_over_at_midnight_in_india(client, freeze_time):
    # Now is Wed 9 Dec 2026. The week began Mon 7 Dec 00:00 IST (= 6 Dec 18:30 UTC) and the month
    # on 1 Dec 00:00 IST (= 30 Nov 18:30 UTC).
    users = {k: await make_user() for k in ("week_start", "before_week", "month_start", "before")}
    await grant(users["week_start"], 10, at=datetime(2026, 12, 6, 18, 30, tzinfo=UTC))
    await grant(users["before_week"], 10, at=datetime(2026, 12, 6, 18, 29, tzinfo=UTC))
    await grant(users["month_start"], 10, at=datetime(2026, 11, 30, 18, 30, tzinfo=UTC))
    await grant(users["before"], 10, at=datetime(2026, 11, 30, 18, 29, tzinfo=UTC))

    async def who(period):
        out = await board(client, period=period)
        return len(out["entries"]), out["period_ends_at"]

    assert (await who("week"))[0] == 1
    assert (await who("month"))[0] == 3
    assert (await who("all"))[0] == 4
    assert (await who("week"))[1].startswith("2026-12-13T18:30")  # next Monday, India time
    assert (await who("month"))[1].startswith("2026-12-31T18:30")
    assert (await who("all"))[1] is None
    freeze_time(datetime(2026, 12, 13, 18, 30, tzinfo=UTC))  # the new week has begun
    assert (await who("week"))[0] == 0


async def test_my_rank_and_the_people_around_me_when_i_am_outside_the_top_50(client):
    me = await make_user()
    others = await people(53)
    for i, u in enumerate(others):
        await grant(u, 1000 - i)
    await grant(me, 500)
    for u in await people(2):
        await grant(u, 100)
    out = await board(client, user=me, period="all")
    assert len(out["entries"]) == 50 and not any(r["is_me"] for r in out["entries"])
    assert out["me"] == {"rank": 54, "points": 500}
    assert [r["rank"] for r in out["around"]] == [52, 53, 54, 55, 56]
    assert [r["is_me"] for r in out["around"]].count(True) == 1
    nobody = await board(client, user=await make_user(), period="all")
    assert nobody["me"] == {"rank": None, "points": 0}


async def test_the_board_can_be_narrowed_to_a_city(client):
    delhi, goa = await make_user(), await make_user()
    async with SessionLocal() as s:
        (await s.get(Profile, delhi.id)).city = "Delhi"  # type: ignore[union-attr]
        (await s.get(Profile, goa.id)).city = "Goa"  # type: ignore[union-attr]
        await s.commit()
    await grant(delhi, 10)
    await grant(goa, 20)
    out = await board(client, period="all", city="delhi")
    assert [(r["city"], r["points"]) for r in out["entries"]] == [("Delhi", 10)]
    assert (await board(client, user=goa, period="all", city="Delhi"))["me"] is None


# ---- admin ----


async def test_only_an_admin_can_adjust_or_revoke_points(client):
    user, other = await make_user(), await make_user()
    for path in (
        f"/api/v1/admin/users/{other.id}/points",
        f"/api/v1/admin/points/{other.id}/revoke",
    ):
        r = await client.post(path, json={"points": 10, "reason": "because"}, headers=auth(user))
        assert r.status_code == 403
    assert (
        await client.get(f"/api/v1/admin/users/{other.id}/points", headers=auth(user))
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/admin/users/{other.id}/points", json={"points": 10, "reason": "x"}
        )
    ).status_code == 401
    assert await balance(other) == (0, 0)


async def test_an_admin_adjustment_is_bounded_audited_and_cannot_take_more_than_there_is(client):
    admin, user = await make_user(role=Role.admin), await make_user()
    url = f"/api/v1/admin/users/{user.id}/points"
    ok = await client.post(
        url, json={"points": 200, "reason": "Great hosting"}, headers=auth(admin)
    )
    assert ok.status_code == 200, ok.text
    assert (ok.json()["balance"], ok.json()["entries"][0]["note"]) == (200, "Great hosting")
    for bad in (0, 1001, -1001):
        r = await client.post(url, json={"points": bad, "reason": "bounds"}, headers=auth(admin))
        assert r.status_code == 422
    short = await client.post(url, json={"points": 5, "reason": "x"}, headers=auth(admin))
    assert short.status_code == 422  # a reason is required
    r = await client.post(url, json={"points": -300, "reason": "too much"}, headers=auth(admin))
    assert (r.status_code, r.json()["code"]) == (409, "not_enough_points")
    assert (
        await client.post(url, json={"points": -50, "reason": "a fix"}, headers=auth(admin))
    ).status_code == 200
    assert await balance(user) == (150, 150)
    async with SessionLocal() as s:
        logs = (await s.scalars(select(AuditLog).where(AuditLog.action == "user.points"))).all()
        assert len(logs) == 2 and logs[0].actor_id == admin.id


async def test_a_revoked_entry_comes_off_everywhere_and_the_job_never_pays_it_again(client):
    admin = await make_user(role=Role.admin)
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, await people(2) + [guest])
    await run_job()
    assert await balance(host) == (95, 95)  # 50 + 15 + the host quest bonus of 30
    host_party = (await entries(host, PointReason.host_party))[0]
    r = await client.post(
        f"/api/v1/admin/points/{host_party.id}/revoke", json={"reason": "fake guests"},
        headers=auth(admin),
    )  # fmt: skip
    assert r.status_code == 200, r.text
    assert await balance(host) == (45, 45)
    assert [x["points"] for x in (await board(client, scope="hosts", period="all"))["entries"]] == [
        15
    ]
    again = await client.post(
        f"/api/v1/admin/points/{host_party.id}/revoke", json={"reason": "fake guests"},
        headers=auth(admin),
    )  # fmt: skip
    assert (again.status_code, again.json()["code"]) == (409, "already_revoked")
    await run_job()
    assert await balance(host) == (45, 45)  # the fact still has its entry, so it is not re-paid
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).where(AuditLog.action == "points.revoke")) == 1


async def test_points_already_spent_cannot_be_revoked(client):
    admin, user = await make_user(role=Role.admin), await make_user(verified=True)
    await grant(user, 100)
    assert (await redeem(client, user, 100)).status_code == 200
    entry = (await entries(user, PointReason.attended))[0]
    r = await client.post(
        f"/api/v1/admin/points/{entry.id}/revoke", json={"reason": "too late"}, headers=auth(admin)
    )
    assert (r.status_code, r.json()["code"]) == (409, "not_enough_points")


async def test_a_public_profile_shows_the_level_unless_the_person_opted_out(client):
    user = await make_user(username="lena")
    await grant(user, 110)
    await grant(user, 10, reason=PointReason.first_attended)
    r = await client.get("/api/v1/u/lena")
    assert r.json()["level"] == {
        "key": "butterfly",
        "name": "social butterfly",
        "min_points": 100,
        "rarity": "uncommon",
    }
    assert r.json()["badges"] == ["first night out"]
    await client.put("/api/v1/me/points/visibility", json={"hidden": True}, headers=auth(user))
    assert (await client.get("/api/v1/u/lena")).json()["level"] is None
    assert (await client.get("/api/v1/u/lena")).json()["badges"] == []
    assert (await client.get("/api/v1/u/nobody-points")).status_code == 404


# ---- streaks ----


def _week(n_weeks_ago):
    """A moment in the middle of the week n weeks before now (Wed 9 Dec 2026)."""
    return NOW - timedelta(weeks=n_weeks_ago)


def test_weeks_run_monday_to_sunday_in_india():
    sunday_night = datetime(2026, 12, 6, 18, 29, tzinfo=UTC)  # Sun 23:59 IST
    monday = datetime(2026, 12, 6, 18, 30, tzinfo=UTC)  # Mon 00:00 IST
    assert goals.week_index(monday) == goals.week_index(sunday_night) + 1
    assert goals.week_key(goals.week_index(NOW)) == "2026-W50"
    assert goals.week_index(NOW) - goals.week_index(NOW - timedelta(weeks=1)) == 1


def test_milestones_fall_at_2_4_and_8_weeks_and_a_gap_starts_again():
    assert goals.milestones({1}) == []
    assert goals.milestones({1, 2}) == [(2, 2)]
    assert goals.milestones(set(range(1, 10))) == [(2, 2), (4, 4), (8, 8)]
    assert goals.milestones({1, 2, 3, 5, 6}) == [(2, 2), (6, 2)]  # week 4 missing: a new run
    assert goals.milestones({1, 2, 3, 4, 6, 7, 8, 9}) == [(2, 2), (4, 4), (7, 2), (9, 4)]


def test_this_week_not_over_yet_so_last_weeks_streak_is_still_alive():
    this = goals.week_index(NOW)
    assert goals.current_streak({this, this - 1, this - 2}, NOW) == 3
    assert goals.current_streak({this - 1, this - 2}, NOW) == 2  # nothing yet this week: alive
    assert goals.current_streak({this - 2, this - 3}, NOW) == 0  # a whole week missed: over
    assert goals.current_streak(set(), NOW) == 0


async def go_out(guest, host, weeks_ago):
    await party_with(host, [guest], ended=_week(weeks_ago))


async def test_a_streak_pays_a_bonus_at_two_and_four_weeks_once(client):
    host, guest = await make_user(is_host=True), await make_user()
    for w in (3, 2, 1, 0):
        await go_out(guest, host, w)
    await run_job()
    await run_job()
    streaks = await entries(guest, PointReason.streak)
    assert sorted(e.points for e in streaks) == [10, 25]
    assert len({e.ref_id for e in streaks}) == 2
    b = (await client.get("/api/v1/me/points", headers=auth(guest))).json()
    assert b["streak"] == {"weeks": 4, "this_week_done": True, "next_at": 8, "next_bonus": 60}
    # 4 x 20, the first-party bonus 10, streak 35, and the "two nights out" quest in both months
    total = 4 * 20 + 10 + 35 + 2 * 20
    assert (await balance(guest))[0] == total


async def test_a_missed_week_breaks_the_streak_and_no_bonus_is_paid(client):
    host, guest = await make_user(is_host=True), await make_user()
    for w in (4, 3, 1, 0):  # nothing two weeks ago
        await go_out(guest, host, w)
    await run_job()
    assert sorted(e.points for e in await entries(guest, PointReason.streak)) == [10, 10]
    b = (await client.get("/api/v1/me/points", headers=auth(guest))).json()
    assert b["streak"]["weeks"] == 2 and b["streak"]["next_at"] == 4


async def test_a_streak_stays_alive_until_the_week_is_over(client):
    host, guest = await make_user(is_host=True), await make_user()
    for w in (2, 1):  # nothing yet this week
        await go_out(guest, host, w)
    await run_job()
    b = (await client.get("/api/v1/me/points", headers=auth(guest))).json()
    assert (b["streak"]["weeks"], b["streak"]["this_week_done"]) == (2, False)


async def test_a_revoked_party_does_not_count_for_a_streak(client):
    admin = await make_user(role=Role.admin)
    host, guest = await make_user(is_host=True), await make_user()
    await go_out(guest, host, 1)
    await go_out(guest, host, 0)
    await run_job()
    assert len(await entries(guest, PointReason.streak)) == 1
    entry = (await entries(guest, PointReason.attended))[0]
    r = await client.post(
        f"/api/v1/admin/points/{entry.id}/revoke", json={"reason": "not really there"},
        headers=auth(admin),
    )  # fmt: skip
    assert r.status_code == 200, r.text
    b = (await client.get("/api/v1/me/points", headers=auth(guest))).json()
    assert b["streak"]["weeks"] == 1


# ---- quests ----


async def quest(client, user, key):
    b = (await client.get("/api/v1/me/points", headers=auth(user))).json()
    return next(q for q in b["quests"] if q["key"] == key)


async def test_quests_are_computed_and_pay_their_bonus_once_a_month(client):
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, [guest], ended=NOW - DAY)
    await run_job()
    q = await quest(client, guest, "go_out")
    assert (q["progress"], q["target"], q["done"], q["bonus"]) == (1, 2, False, 20)
    assert await entries(guest, PointReason.quest) == []
    await party_with(host, [guest], ended=NOW - 2 * DAY)
    await run_job()
    await run_job()
    assert (await quest(client, guest, "go_out"))["done"] is True
    paid = await entries(guest, PointReason.quest)
    assert [e.points for e in paid] == [20]
    assert (await balance(guest))[0] == 70


async def test_the_host_friend_and_review_quests(client):
    host = await make_user(is_host=True)
    await party_with(host, await people(1))
    friend = await make_user()
    async with SessionLocal() as s:
        p = await s.get(Profile, friend.id)
        p.referred_by, p.referral_rewarded_at = host.id, NOW - DAY  # type: ignore[union-attr]
        await s.commit()
    await write_reviews(host, 3, NOW - DAY)
    await run_job()
    paid = sorted(e.points for e in await entries(host, PointReason.quest))
    assert paid == [15, 30, 40]
    assert [(await quest(client, host, k))["done"] for k in ("host", "invite", "review")] == [
        True
    ] * 3


async def test_a_quest_counts_only_this_months_work_and_last_month_pays_once(client, freeze_time):
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, [guest], ended=datetime(2026, 11, 20, 12, tzinfo=UTC))
    await party_with(host, [guest], ended=NOW - DAY)  # one this month, one last month
    await run_job()
    assert (await quest(client, guest, "go_out"))["progress"] == 1  # last month does not carry over
    assert await entries(guest, PointReason.quest) == []
    await party_with(host, [guest], ended=datetime(2026, 11, 25, 12, tzinfo=UTC))  # November's 2nd
    await run_job()
    await run_job()
    paid = await entries(guest, PointReason.quest)
    assert len(paid) == 1 and paid[0].earned_at.month == 11  # counted in November, paid once


async def test_a_revoked_entry_does_not_count_towards_a_quest(client):
    admin = await make_user(role=Role.admin)
    host, guest = await make_user(is_host=True), await make_user()
    await party_with(host, [guest], ended=NOW - DAY)
    await party_with(host, [guest], ended=NOW - 2 * DAY)
    await run_job()
    entry = (await entries(guest, PointReason.attended))[0]
    await client.post(
        f"/api/v1/admin/points/{entry.id}/revoke", json={"reason": "not there"}, headers=auth(admin)
    )
    assert (await quest(client, guest, "go_out"))["progress"] == 1


async def test_only_a_verified_person_can_redeem(client):
    me = await make_user()  # not face-verified
    await grant(me, 450)
    r = await redeem(client, me, 100)
    assert r.status_code == 403 and r.json()["code"] == "verification_required"
    assert await balance(me) == (450, 450) and await credit(me) == 0


async def test_badges_show_progress_unlock_at_their_target_and_a_revoked_entry_takes_one_back(
    client,
):
    admin, me = await make_user(role=Role.admin), await make_user()
    for _ in range(4):
        await grant(me, 20)
    await grant(me, 10, reason=PointReason.first_attended)

    async def badges():
        b = (await client.get("/api/v1/me/points", headers=auth(me))).json()["badges"]
        return {x["key"]: (x["progress"], x["target"], x["earned"]) for x in b}

    got = await badges()
    assert got["first_night"] == (1, 1, True)
    assert got["regular"] == (4, 5, False)
    assert got["host_debut"] == (0, 1, False)
    await grant(me, 20)
    assert (await badges())["regular"] == (5, 5, True)
    last = (await entries(me, PointReason.attended))[0]
    r = await client.post(
        f"/api/v1/admin/points/{last.id}/revoke", json={"reason": "refunded"}, headers=auth(admin)
    )
    assert r.status_code == 200, r.text
    assert (await badges())["regular"] == (4, 5, False)
