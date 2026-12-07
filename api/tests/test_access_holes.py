"""Access holes found in review: host approval, listing review, suspension, verification."""

import uuid
from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.images import png
from factories.parties import make_party
from factories.users import auth, make_trusted_host, make_user
from sqlalchemy import select
from test_parties import complete_draft, submit

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingMode, PartyStatus, Role
from app.models.party import Party, TicketTier
from app.services import bookings
from app.services.tickets import make_ticket_token

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


async def test_a_new_profile_photo_needs_a_new_face_check(client):
    u = await make_user(verified=True, username="victim1")
    r = await client.put(
        "/api/v1/me/photo", headers=auth(u), files={"file": ("x.png", png(), "image/png")}
    )
    assert r.status_code == 200, r.text
    assert r.json()["verification_status"] == "none"
    assert (await client.get("/api/v1/u/victim1")).json()["verified"] is False


async def test_a_rejected_listing_goes_back_to_review_even_for_a_trusted_host(client):
    host, admin = await make_trusted_host(), await make_user(role=Role.admin)
    pid = await complete_draft(client, host)
    assert (await submit(client, host, pid)).json()["party"]["status"] == "live"
    async with SessionLocal() as s:  # pulled back to review (e.g. two fake-listing reports)
        p = await s.get(Party, uuid.UUID(pid))
        assert p is not None
        p.status = PartyStatus.in_review
        await s.commit()
    r = await client.post(
        f"/api/v1/admin/parties/{pid}/reject", headers=auth(admin),
        json={"reason": "This is a scam listing, removed"},
    )  # fmt: skip
    assert r.json()["status"] == "rejected", r.text
    assert (await submit(client, host, pid)).json()["party"]["status"] == "in_review"


async def test_a_suspended_guest_is_refused_at_the_door(client, freeze_time):
    now = NOW + timedelta(hours=8)
    freeze_time(now)
    host, admin, guest = await make_user(), await make_user(role=Role.admin), await make_user()
    party = await make_party(
        host, start_at=now + timedelta(hours=1), end_at=now + timedelta(hours=5)
    )
    b = await make_booking(party, guest)
    r = await client.post(
        f"/api/v1/admin/users/{guest.id}/suspend", headers=auth(admin),
        json={"reason": "harassed guests at a party"},
    )  # fmt: skip
    assert r.status_code == 204, r.text
    r = await client.post(
        "/api/v1/host/checkin", headers=auth(host), json={"token": make_ticket_token(b.id)}
    )
    assert (r.status_code, r.json()["code"]) == (409, "guest_suspended")


async def test_the_waitlist_never_skips_the_hosts_approval(client, freeze_time):
    freeze_time(NOW)
    host = await make_user(username="hosty")
    party = await make_party(
        host, start_at=NOW + timedelta(days=5), tiers=[("R", 50000, 1, 0)], capacity=1
    )
    async with SessionLocal() as s:
        p = await s.get(Party, party.id)
        assert p is not None
        p.booking_mode = BookingMode.request
        await s.commit()
        tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one()
    a = await make_user()
    r = await client.post("/api/v1/bookings", headers=auth(a), json={"tier_id": str(tier.id)})
    bid = uuid.UUID(r.json()["id"])
    async with SessionLocal() as s:
        await bookings.approve_request(s, bid, host.id)
        await s.commit()
    b = await make_user()  # sold out now; a stranger joins the waitlist
    r = await client.post(
        f"/api/v1/parties/{party.id}/waitlist", headers=auth(b), json={"tier_id": str(tier.id)}
    )
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/v1/me/bookings/{bid}/cancel", headers=auth(a))
    assert r.status_code == 200, r.text
    async with SessionLocal() as s:
        got = (await s.scalars(select(Booking).where(Booking.guest_id == b.id))).all()
        assert list(got) == []  # still waiting: the host approves each person at this party
