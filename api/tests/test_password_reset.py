import logging
import re
from datetime import timedelta

from factories.users import PASSWORD, make_user
from sqlalchemy import select

from app.core import clock
from app.core.db import SessionLocal
from app.models.enums import ProfileStatus
from app.models.password_reset import PasswordReset
from app.models.user import RefreshToken
from app.services.mailer import deliver_due

BASE = "/api/v1/auth"


def token_from(caplog):
    text = " ".join(r.getMessage() for r in caplog.records if r.name == "email")
    found = re.search(r"token=([\w-]+)", text)
    return found.group(1) if found else None


async def ask(client, email):
    r = await client.post(f"{BASE}/password/forgot", json={"email": email})
    await deliver_due()  # emails go through the outbox; the worker sends them
    return r


async def test_the_reset_link_changes_the_password_once_and_signs_everyone_out(
    client, caplog, freeze_time
):
    freeze_time(clock.utcnow())
    caplog.set_level(logging.WARNING, logger="email")
    user = await make_user(email="reset@example.com")
    login = await client.post(f"{BASE}/login", json={"email": user.email, "password": PASSWORD})
    assert login.status_code == 200
    assert (await ask(client, "reset@example.com")).status_code == 204
    token = token_from(caplog)
    assert token
    r = await client.post(
        f"{BASE}/password/reset", json={"token": token, "password": "brand-new-pass"}
    )
    assert r.status_code == 204
    assert (
        await client.post(f"{BASE}/login", json={"email": user.email, "password": PASSWORD})
    ).status_code == 401
    ok = await client.post(
        f"{BASE}/login", json={"email": user.email, "password": "brand-new-pass"}
    )
    assert ok.status_code == 200
    again = await client.post(
        f"{BASE}/password/reset", json={"token": token, "password": "another-pass-1"}
    )
    assert again.status_code == 400 and again.json()["code"] == "invalid_reset"
    refresh = await client.post(
        f"{BASE}/refresh", json={"refresh_token": login.json()["refresh_token"]}
    )
    assert refresh.status_code == 401  # the old session is gone
    async with SessionLocal() as s:
        stored = (await s.scalars(select(PasswordReset.token_hash))).one()
    assert token not in stored and len(stored) == 64  # only a hash is kept


async def test_asking_for_a_reset_never_reveals_whether_the_email_exists(client, caplog):
    caplog.set_level(logging.WARNING, logger="email")
    await make_user(email="real@example.com")
    known, unknown = await ask(client, "real@example.com"), await ask(client, "nobody@example.com")
    assert known.status_code == unknown.status_code == 204 and known.content == unknown.content
    assert sum(1 for r in caplog.records if r.name == "email") == 1


async def test_asking_again_does_not_cancel_the_first_link_and_using_one_spends_all(
    client, caplog, freeze_time
):
    now = clock.utcnow()
    freeze_time(now)
    caplog.set_level(logging.WARNING, logger="email")
    await make_user(email="late@example.com")
    await ask(client, "late@example.com")
    first = token_from(caplog)
    caplog.clear()
    await ask(client, "late@example.com")  # a stranger asking again must not kill the owner's link
    second = token_from(caplog)
    assert first != second
    ok = await client.post(
        f"{BASE}/password/reset", json={"token": first, "password": "brand-new-pass"}
    )
    assert ok.status_code == 204
    r = await client.post(
        f"{BASE}/password/reset", json={"token": second, "password": "other-new-pass"}
    )
    assert r.status_code == 400  # changing the password spent every link


async def test_links_expire_after_thirty_minutes(client, caplog, freeze_time):
    now = clock.utcnow()
    freeze_time(now)
    caplog.set_level(logging.WARNING, logger="email")
    await make_user(email="slow@example.com")
    await ask(client, "slow@example.com")
    token = token_from(caplog)
    freeze_time(now + timedelta(minutes=31))
    r = await client.post(
        f"{BASE}/password/reset", json={"token": token, "password": "brand-new-pass"}
    )
    assert r.status_code == 400


async def test_suspended_people_get_no_link_and_bad_input_is_refused(client, caplog):
    caplog.set_level(logging.WARNING, logger="email")
    await make_user(email="banned@example.com", status=ProfileStatus.suspended)
    assert (await ask(client, "banned@example.com")).status_code == 204
    assert token_from(caplog) is None
    assert (
        await client.post(
            f"{BASE}/password/reset", json={"token": "x" * 30, "password": "brand-new-pass"}
        )
    ).status_code == 400
    assert (
        await client.post(f"{BASE}/password/reset", json={"token": "x" * 30, "password": "short"})
    ).status_code == 422
    assert (await ask(client, "not-an-email")).status_code == 422


async def test_reset_requests_are_rate_limited(client):
    await make_user(email="spam@example.com")
    codes = [(await ask(client, "spam@example.com")).status_code for _ in range(4)]
    assert codes == [204, 204, 204, 429]
    async with SessionLocal() as s:
        assert len((await s.scalars(select(RefreshToken.id))).all()) == 0
