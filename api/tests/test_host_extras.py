from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models.announcement import Announcement
from app.models.booking import Booking
from app.models.enums import BookingStatus, NotificationKind, PartyStatus, PayoutStatus
from app.models.notification import Notification
from app.models.party import Party, TicketTier
from app.models.payout import Payout

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def live_party(host, **kw):
    return await make_party(host, start_at=NOW + timedelta(days=3), **kw)


# ---- a series of repeating parties ----


async def test_repeat_makes_dated_drafts_linked_as_a_series_with_shifted_early_bird_ends(client):
    host = await make_user(is_host=True)
    party = await live_party(host, tiers=[("Early bird", 30000, 5, 0), ("Regular", 50000, 15, 0)])
    async with SessionLocal() as s:
        tier = (await s.scalars(select(TicketTier).where(TicketTier.name == "Early bird"))).one()
        tier.sale_ends_at = NOW + timedelta(days=1)
        await s.commit()
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/repeat",
        json={"every": "weekly", "count": 3},
        headers=auth(host),
    )
    assert r.status_code == 201, r.text
    drafts = r.json()
    assert len(drafts) == 3 and {d["status"] for d in drafts} == {"draft"}
    assert len({d["series_id"] for d in drafts}) == 1 and drafts[0]["series_id"] is not None
    starts = [datetime.fromisoformat(d["start_at"]) for d in drafts]
    assert starts == [NOW + timedelta(days=3 + 7 * i) for i in (1, 2, 3)]
    first = drafts[0]
    early = next(t for t in first["tiers"] if t["name"] == "Early bird")
    assert datetime.fromisoformat(early["sale_ends_at"]) == NOW + timedelta(days=1 + 7)
    assert first["full_address"]  # the private address came along for the host
    again = await client.post(  # asking again continues after the last date, never doubles up
        f"/api/v1/host/parties/{party.id}/repeat",
        json={"every": "weekly", "count": 1},
        headers=auth(host),
    )
    assert datetime.fromisoformat(again.json()[0]["start_at"]) == NOW + timedelta(days=3 + 7 * 4)
    async with SessionLocal() as s:
        assert str((await s.get(Party, party.id)).series_id) == drafts[0]["series_id"]


async def test_repeat_is_limited_and_only_for_my_own_party(client):
    host = await make_user(is_host=True)
    party = await live_party(host)
    other = await make_user(is_host=True)
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/repeat",
        json={"every": "weekly", "count": 2},
        headers=auth(other),
    )
    assert r.status_code == 404
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/repeat",
        json={"every": "weekly", "count": 9},
        headers=auth(host),
    )
    assert r.status_code == 422
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/repeat",
        json={"every": "daily", "count": 2},
        headers=auth(host),
    )
    assert r.status_code == 422


# ---- co-hosts at the door ----


async def test_an_invited_cohost_can_see_the_guest_list_and_check_people_in_but_not_manage(client):
    host = await make_user(username="hosty", is_host=True)
    helper = await make_user(username="helper")
    party = await live_party(host)
    guest = await make_user()
    booking = await make_booking(party, guest)
    async with SessionLocal() as s:
        p = await s.get(Party, party.id)
        p.start_at, p.end_at = NOW - timedelta(minutes=5), NOW + timedelta(hours=3)
        await s.commit()
    # before the invitation: nothing
    assert (
        await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(helper))
    ).status_code == 404
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/cohosts", json={"username": "Helper"}, headers=auth(host)
    )
    assert r.status_code == 204, r.text
    # invited but not accepted: still nothing
    assert (
        await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(helper))
    ).status_code == 404
    inv = (await client.get("/api/v1/me/cohosting", headers=auth(helper))).json()
    assert inv[0]["party_id"] == str(party.id) and inv[0]["accepted"] is False
    assert (
        await client.post(f"/api/v1/me/cohosting/{party.id}/accept", headers=auth(helper))
    ).status_code == 204
    g = await client.get(f"/api/v1/host/parties/{party.id}/guests", headers=auth(helper))
    assert g.status_code == 200 and len(g.json()["guests"]) == 1
    ok = await client.post(
        f"/api/v1/host/parties/{party.id}/bookings/{booking.id}/check-in", headers=auth(helper)
    )
    assert ok.status_code == 200, ok.text
    # what a co-host cannot do
    assert (
        await client.get(f"/api/v1/host/parties/{party.id}", headers=auth(helper))
    ).status_code in (403, 404)
    assert (
        await client.post(
            f"/api/v1/host/parties/{party.id}/cancel",
            headers=auth(helper),
            json={"reason": "nope nope"},
        )
    ).status_code in (403, 404)
    mine = await client.get("/api/v1/host/earnings", headers=auth(helper))
    assert mine.status_code == 403 or mine.json()["rows"] == []  # never the host's money
    assert (
        await client.post(f"/api/v1/host/bookings/{booking.id}/approve", headers=auth(helper))
    ).status_code in (403, 404)
    async with SessionLocal() as s:
        assert (await s.get(Booking, booking.id)).status == BookingStatus.checked_in


async def test_cohosts_are_limited_removable_and_cannot_be_forced(client):
    host = await make_user(is_host=True)
    party = await live_party(host)
    names = []
    for i in range(4):
        u = await make_user(username=f"helper{i}")
        names.append(u)
    for u in names[:3]:
        r = await client.post(
            f"/api/v1/host/parties/{party.id}/cohosts",
            json={"username": (await _name(u))},
            headers=auth(host),
        )
        assert r.status_code == 204
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/cohosts", json={"username": "helper3"}, headers=auth(host)
    )
    assert r.status_code == 409
    team = (await client.get(f"/api/v1/host/parties/{party.id}/cohosts", headers=auth(host))).json()
    assert len(team) == 3 and not any(m["accepted"] for m in team)
    await client.post(f"/api/v1/me/cohosting/{party.id}/accept", headers=auth(names[0]))
    # the host removes one; another leaves on their own; a stranger cannot remove anyone
    assert (
        await client.delete(f"/api/v1/host/parties/{party.id}/cohosts/helper1", headers=auth(host))
    ).status_code == 204
    assert (
        await client.delete(
            f"/api/v1/host/parties/{party.id}/cohosts/helper0", headers=auth(names[0])
        )
    ).status_code == 204
    assert (
        await client.delete(
            f"/api/v1/host/parties/{party.id}/cohosts/helper2", headers=auth(names[3])
        )
    ).status_code == 404
    assert (
        len(
            (
                await client.get(f"/api/v1/host/parties/{party.id}/cohosts", headers=auth(host))
            ).json()
        )
        == 1
    )
    assert (
        await client.post(
            f"/api/v1/host/parties/{party.id}/cohosts",
            json={"username": "ghost"},
            headers=auth(host),
        )
    ).status_code == 404


async def _name(user):
    from app.models.profile import Profile

    async with SessionLocal() as s:
        return (await s.get(Profile, user.id)).username


# ---- updates to everyone with a ticket ----


async def test_an_update_reaches_every_ticket_holder_once_and_nobody_else(client):
    host = await make_user(is_host=True)
    party = await live_party(host)
    paid, waiting, outsider = await make_user(), await make_user(), await make_user()
    unpaid = await make_user()
    await make_booking(party, paid)
    await make_booking(party, waiting, status=BookingStatus.requested)  # not a ticket holder yet
    await make_booking(party, unpaid, status=BookingStatus.pending_payment)  # a hold is not paid
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/announcements",
        json={"text": "Parking is on the left."},
        headers=auth(host),
    )
    assert r.status_code == 201, r.text
    async with SessionLocal() as s:
        got = (
            await s.scalars(
                select(Notification.user_id).where(
                    Notification.kind == NotificationKind.new_announcement
                )
            )
        ).all()
        assert got == [paid.id]
    seen = await client.get(f"/api/v1/parties/{party.id}/announcements", headers=auth(paid))
    assert seen.json()[0]["text"] == "Parking is on the left."
    held = await client.get(f"/api/v1/parties/{party.id}/announcements", headers=auth(unpaid))
    assert held.status_code in (403, 404)
    assert (
        await client.get(f"/api/v1/parties/{party.id}/announcements", headers=auth(outsider))
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/parties/{party.id}/announcements", headers=auth(host))
    ).status_code == 200


async def test_updates_are_limited_per_day_and_only_the_host_can_send_them(client):
    host = await make_user(is_host=True)
    party = await live_party(host)
    for i in range(3):
        r = await client.post(
            f"/api/v1/host/parties/{party.id}/announcements",
            json={"text": f"Update number {i}"},
            headers=auth(host),
        )
        assert r.status_code == 201
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/announcements",
        json={"text": "One more please"},
        headers=auth(host),
    )
    assert r.status_code == 429
    other = await make_user(is_host=True)
    r = await client.post(
        f"/api/v1/host/parties/{party.id}/announcements",
        json={"text": "Hijacked"},
        headers=auth(other),
    )
    assert r.status_code == 404
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(Announcement)) == 3


async def test_no_updates_for_a_party_that_is_over_or_not_live(client):
    host = await make_user(is_host=True)
    over = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=NOW - timedelta(days=2),
        end_at=NOW - timedelta(days=1),
    )
    draft = await make_party(host, status=PartyStatus.draft)
    for p in (over, draft):
        r = await client.post(
            f"/api/v1/host/parties/{p.id}/announcements",
            json={"text": "Anyone there?"},
            headers=auth(host),
        )
        assert r.status_code == 409


# ---- spreadsheets ----


async def test_the_guest_csv_has_first_names_and_defangs_spreadsheet_formulas(client):
    host = await make_user(is_host=True)
    party = await live_party(host)
    guest = await make_user(full_name="Asha Rao")
    b = await make_booking(party, guest, quantity=2)
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        row.companions = ['=HYPERLINK("http://evil","x")', "Meera"]
        row.request_note = "+cmd|' /C calc'!A0"
        await s.commit()
    r = await client.get(f"/api/v1/host/parties/{party.id}/guests.csv", headers=auth(host))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("First name,Seats")
    assert "Asha" in lines[1] and "Rao" not in r.text  # first name only
    assert "'=HYPERLINK" in r.text and ",=HYPERLINK" not in r.text  # defanged
    assert "'+cmd" in r.text
    stranger = await make_user(is_host=True)
    assert (
        await client.get(f"/api/v1/host/parties/{party.id}/guests.csv", headers=auth(stranger))
    ).status_code == 404


async def test_the_earnings_statement_adds_up_by_financial_year(client):
    host = await make_user(is_host=True)
    past = NOW - timedelta(days=10)
    party = await make_party(
        host,
        status=PartyStatus.completed,
        start_at=past - timedelta(hours=4),
        end_at=past,
        tiers=[("Regular", 50000, 20, 0)],
    )
    b = await make_booking(
        party, await make_user(), status=BookingStatus.completed, commission_bps=1000
    )
    async with SessionLocal() as s:
        row = await s.get(Booking, b.id)
        row.platform_credit_paise = 5000
        row.discount_paise = 5000
        row.amount_paise = 45000
        s.add(
            Payout(
                party_id=party.id,
                host_id=host.id,
                amount_paise=45500,
                status=PayoutStatus.paid,
                release_after=past,
                paid_at=past,
                payment_reference="UTR123",
            )
        )
        await s.commit()
    r = await client.get("/api/v1/host/earnings", headers=auth(host))
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["fy_label"] == "2026-27"
    row = e["rows"][0]
    # 450 rupees of ticket, 10% commission = 45, plus our 50 rupee discount added: 455
    assert (
        row["ticket_paise"],
        row["commission_paise"],
        row["platform_topup_paise"],
        row["net_paise"],
    ) == (45000, 4500, 5000, 45500)
    assert e["paid_paise"] == 45500 and row["reference"] == "UTR123"
    csv = await client.get("/api/v1/host/earnings.csv", headers=auth(host))
    assert "Total 2026-27" in csv.text and "455.00" in csv.text and "UTR123" in csv.text
    last_year = await client.get("/api/v1/host/earnings", params={"fy": 2025}, headers=auth(host))
    assert last_year.json()["rows"] == [] and last_year.json()["net_paise"] == 0


# ---- the first-booking checklist ----


async def test_the_checklist_moves_with_real_progress(client):
    user = await make_user(is_host=True)
    c = (await client.get("/api/v1/host/checklist", headers=auth(user))).json()
    assert c["total"] == 8 and c["done"] == 0
    assert [s["key"] for s in c["steps"]][:2] == ["identity", "phone"]
    party = await live_party(user)
    guest = await make_user()
    await make_booking(party, guest)
    c = (await client.get("/api/v1/host/checklist", headers=auth(user))).json()
    done = {s["key"] for s in c["steps"] if s["done"]}
    assert {"draft", "submit", "live", "booking"} <= done and "identity" not in done
