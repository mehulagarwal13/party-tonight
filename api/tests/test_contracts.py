import uuid
from datetime import date

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.enums import BookingStatus
from app.services.access import address_for
from app.services.pricing import quote
from app.services.tickets import make_ticket_token, parse_ticket_token
from app.services.verification import age_gate

# ---------- QR tickets ----------


def test_ticket_token_round_trip_and_forgery():
    bid = uuid.uuid4()
    token = make_ticket_token(bid)
    assert parse_ticket_token(token) == bid
    assert parse_ticket_token(f" {token} ") == bid  # scanners add whitespace
    other = uuid.uuid4()
    assert parse_ticket_token(f"{other}.{token.split('.')[1]}") is None  # mac of another ticket
    mac = token.split(".")[1]
    assert parse_ticket_token(f"{bid}.{'0' * len(mac)}") is None
    for junk in ("", "x", "not-a-uuid.abc", f"{bid}", f"{bid}."):
        assert parse_ticket_token(junk) is None


# ---------- pricing ----------


def test_quote_matches_the_plan_example():
    q = quote(60000, 1, fee_bps=500, commission_bps=500)  # Rs 600 ticket
    assert (q.ticket_paise, q.fee_paise, q.total_charge_paise) == (60000, 3000, 63000)
    assert (q.commission_paise, q.host_net_paise) == (3000, 57000)
    assert q.fee_paise + q.commission_paise == 6000  # platform gross: Rs 60


def test_quote_quantity_free_and_rounding():
    assert quote(50000, 3, fee_bps=500, commission_bps=500).total_charge_paise == 157500
    free = quote(0, 2, fee_bps=500, commission_bps=500)
    assert (free.total_charge_paise, free.host_net_paise) == (0, 0)
    assert quote(99, 1, fee_bps=500, commission_bps=500).fee_paise == 5  # 4.95 rounds half up


# ---------- age gate ----------


def test_age_gate():
    age_gate(date(2000, 1, 1), 21, date(2026, 1, 1))  # 26: fine
    age_gate(date(2005, 5, 1), 21, date(2026, 5, 1))  # exactly 21 today: fine
    with pytest.raises(Exception, match="21 or older"):
        age_gate(date(2005, 5, 2), 21, date(2026, 5, 1))  # turns 21 tomorrow


# ---------- who may see the address ----------


async def test_address_visibility_matrix():
    host, guest, stranger = await make_user(), await make_user(), await make_user()
    party = await make_party(host, address="12 Secret Lane")
    async with SessionLocal() as s:
        assert (await address_for(s, party.id, host.id)).full_address == "12 Secret Lane"  # type: ignore[union-attr]
        assert await address_for(s, party.id, stranger.id) is None
        assert await address_for(s, party.id, guest.id) is None  # no booking yet
        assert await address_for(s, uuid.uuid4(), host.id) is None  # unknown party
    for status, allowed in [
        (BookingStatus.requested, False),
        (BookingStatus.pending_payment, False),
        (BookingStatus.expired, False),
        (BookingStatus.cancelled_by_guest, False),
        (BookingStatus.rejected, False),
        (BookingStatus.confirmed, True),
        (BookingStatus.checked_in, True),
    ]:
        g = await make_user()
        await make_booking(party, g, status=status)
        async with SessionLocal() as s:
            got = await address_for(s, party.id, g.id)
            assert (got is not None) is allowed, status
    other_party = await make_party(host, address="Elsewhere")
    async with (
        SessionLocal() as s
    ):  # a confirmed booking on ANOTHER party gives no access to this one
        g = await make_user()
        await make_booking(other_party, g)
        assert await address_for(s, party.id, g.id) is None


# ---------- booking constraints ----------


async def test_only_one_active_booking_per_guest_per_party():
    host, guest = await make_user(), await make_user()
    party = await make_party(host)
    first = await make_booking(party, guest, status=BookingStatus.pending_payment)
    with pytest.raises(IntegrityError):
        await make_booking(party, guest, status=BookingStatus.confirmed)
    async with SessionLocal() as s:  # once the first is over, the guest can book again
        row = await s.get(Booking, first.id)
        row.status = BookingStatus.expired  # type: ignore[union-attr]
        await s.commit()
    await make_booking(party, guest, status=BookingStatus.confirmed)


async def test_booking_quantity_is_one_to_four():
    host, guest = await make_user(), await make_user()
    party = await make_party(host)
    with pytest.raises(IntegrityError):
        await make_booking(party, guest, quantity=5)
