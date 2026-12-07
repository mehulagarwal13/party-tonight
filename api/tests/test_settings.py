import pytest
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import ApiError
from app.models.enums import Role
from app.models.setting import Setting
from app.services import settings as svc

URL = "/api/v1/admin/settings"


@pytest.fixture(autouse=True)
def _fresh_cache():
    svc.clear_cache()
    yield
    svc.clear_cache()


async def test_defaults_come_from_config_when_nothing_is_stored():
    async with SessionLocal() as s:
        r = await svc.get_rates(s)
    assert (r.guest_fee_bps, r.host_commission_bps) == (500, 500)
    assert r.guest_fee_bps == get_settings().guest_fee_bps


async def test_set_then_read_in_the_same_process_is_immediate():
    async with SessionLocal() as s:
        assert await svc.get_int(s, "guest_fee_bps") == 500  # primes the cache
        await svc.set_int(s, "guest_fee_bps", 700)
        await s.commit()
    async with SessionLocal() as s:
        assert await svc.get_int(s, "guest_fee_bps") == 700
        assert await svc.get_int(s, "host_commission_bps") == 500  # untouched


async def test_reads_are_cached_until_the_ttl(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(svc.time, "monotonic", lambda: now[0])
    async with SessionLocal() as s:
        assert await svc.get_int(s, "guest_fee_bps") == 500
        s.add(Setting(key="guest_fee_bps", value="900"))  # changed behind the cache's back
        await s.commit()
    async with SessionLocal() as s:
        assert await svc.get_int(s, "guest_fee_bps") == 500  # still cached
        now[0] += svc.CACHE_SECONDS + 1
        assert await svc.get_int(s, "guest_fee_bps") == 900  # expired, re-read


@pytest.mark.parametrize("bad", [-1, svc.MAX_BPS + 1])
async def test_service_rejects_out_of_range_values(bad):
    async with SessionLocal() as s:
        with pytest.raises(ApiError) as e:
            await svc.set_int(s, "guest_fee_bps", bad)
    assert e.value.status_code == 422


async def test_unknown_key_is_refused():
    async with SessionLocal() as s:
        with pytest.raises(KeyError):
            await svc.get_int(s, "nope")


async def test_admin_can_read_and_change_rates(client):
    admin = await make_user(role=Role.admin)
    payout_defaults = {
        "payout_mode": "manual", "auto_payout_max_paise": 2_000_000, "tds_bps": 0,
        "superhost_commission_bps": 300,
    }  # fmt: skip
    assert (await client.get(URL, headers=auth(admin))).json() == {
        "guest_fee_bps": 500,
        "host_commission_bps": 500,
        **payout_defaults,
    }
    r = await client.patch(URL, json={"guest_fee_bps": 300}, headers=auth(admin))
    assert r.status_code == 200 and r.json() == {
        "guest_fee_bps": 300,
        "host_commission_bps": 500,
        **payout_defaults,
    }
    r = await client.patch(URL, json={"host_commission_bps": 0}, headers=auth(admin))  # 0 is valid
    assert r.json() == {"guest_fee_bps": 300, "host_commission_bps": 0, **payout_defaults}
    async with SessionLocal() as s:
        rows = {x.key: x.value for x in await s.scalars(select(Setting))}
    assert rows == {"guest_fee_bps": "300", "host_commission_bps": "0"}


@pytest.mark.parametrize(
    "body",
    [{"guest_fee_bps": -1}, {"guest_fee_bps": 2501}, {"guest_fee_bps": "x"}, {"surprise": 1}],
)
async def test_patch_rejects_bad_input_and_changes_nothing(client, body):
    admin = await make_user(role=Role.admin)
    r = await client.patch(URL, json=body, headers=auth(admin))
    assert r.status_code == 422
    assert (await client.get(URL, headers=auth(admin))).json()["guest_fee_bps"] == 500


async def test_non_admins_and_anonymous_are_refused(client):
    user = await make_user()
    for method in (client.get, client.patch):
        kwargs = {"json": {"guest_fee_bps": 100}} if method == client.patch else {}
        assert (await method(URL, headers=auth(user), **kwargs)).status_code == 403
        assert (await method(URL, **kwargs)).status_code == 401
    async with SessionLocal() as s:
        assert await svc.get_int(s, "guest_fee_bps") == 500
