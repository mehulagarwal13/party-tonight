from datetime import UTC, datetime, timedelta

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import make_user
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.models.booking import Booking
from app.models.host_account import HostAccount
from app.services import settings as svc
from app.services.pricing import fees_for_host, quote

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _setup(freeze_time):
    freeze_time(NOW)
    svc.clear_cache()
    yield
    svc.clear_cache()


async def _host(override: int | None = None, until: datetime | None = None):
    host = await make_user()
    async with SessionLocal() as s:
        s.add(HostAccount(user_id=host.id, commission_bps_override=override, override_until=until))
        await s.commit()
    return host


async def _rates(host_id):
    async with SessionLocal() as s:
        return await fees_for_host(s, host_id)


async def test_host_without_an_account_pays_the_platform_rates():
    host = await make_user()
    r = await _rates(host.id)
    assert (r.guest_fee_bps, r.host_commission_bps) == (500, 500)


async def test_account_without_an_offer_pays_the_platform_rates():
    r = await _rates((await _host()).id)
    assert r.host_commission_bps == 500


async def test_offer_applies_before_it_ends_and_never_touches_the_guest_fee():
    host = await _host(0, NOW + timedelta(days=30))
    r = await _rates(host.id)
    assert (r.guest_fee_bps, r.host_commission_bps) == (500, 0)
    q = quote(60000, 1, fee_bps=r.guest_fee_bps, commission_bps=r.host_commission_bps)
    assert (q.fee_paise, q.commission_paise, q.host_net_paise) == (3000, 0, 60000)


async def test_offer_ends_exactly_at_override_until(freeze_time):
    host = await _host(100, NOW + timedelta(hours=1))
    freeze_time(NOW + timedelta(hours=1) - timedelta(seconds=1))
    assert (await _rates(host.id)).host_commission_bps == 100
    freeze_time(NOW + timedelta(hours=1))  # the moment it ends, it is over
    assert (await _rates(host.id)).host_commission_bps == 500
    freeze_time(NOW + timedelta(days=9))
    assert (await _rates(host.id)).host_commission_bps == 500


async def test_offer_follows_the_platform_guest_fee_when_an_admin_changes_it():
    host = await _host(0, NOW + timedelta(days=1))
    async with SessionLocal() as s:
        await svc.set_int(s, "guest_fee_bps", 800)
        await svc.set_int(s, "host_commission_bps", 900)
        await s.commit()
    r = await _rates(host.id)
    assert (r.guest_fee_bps, r.host_commission_bps) == (800, 0)  # offer beats the new 900
    other = await make_user()
    assert (await _rates(other.id)).host_commission_bps == 900


async def test_changing_a_rate_does_not_alter_an_existing_booking():
    host, guest = await make_user(), await make_user()
    booking = await make_booking(await make_party(host), guest)
    async with SessionLocal() as s:
        row = await s.get(Booking, booking.id)
        assert row is not None
        row.commission_bps = (await fees_for_host(s, host.id)).host_commission_bps
        await s.commit()
    async with SessionLocal() as s:
        await svc.set_int(s, "host_commission_bps", 1200)
        await s.commit()
    async with SessionLocal() as s:
        stored = await s.get(Booking, booking.id)
        assert stored is not None and stored.commission_bps == 500  # priced at booking time
        assert (await fees_for_host(s, host.id)).host_commission_bps == 1200  # new bookings


@pytest.mark.parametrize(
    "override, until",
    [(100, None), (None, NOW + timedelta(days=1)), (-1, NOW), (2501, NOW)],
)
async def test_database_refuses_half_or_silly_offers(override, until):
    host = await make_user()
    async with SessionLocal() as s:
        s.add(HostAccount(user_id=host.id, commission_bps_override=override, override_until=until))
        with pytest.raises(IntegrityError):
            await s.commit()
