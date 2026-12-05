import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.enums import Role, VerificationStatus
from app.models.host_account import HostAccount
from app.models.profile import Profile
from app.models.user import User
from app.models.verification import OtpCode, Verification
from app.services import phone as phone_service

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
DOB = date(1998, 1, 1)


@pytest.fixture
def gates(monkeypatch):
    """Switch the trust gates on (the test suite runs with them off)."""
    monkeypatch.setattr(get_settings(), "enforce_trust_gates", True)


@pytest.fixture
def sms(monkeypatch):
    """Capture the codes the console sender would print."""
    sent: list[tuple[str, str]] = []

    class Capture:
        async def send(self, phone: str, code: str) -> None:
            sent.append((phone, code))

    monkeypatch.setattr(phone_service, "get_otp_sender", lambda: Capture())
    return sent


async def profile_of(user) -> Profile:
    async with SessionLocal() as s:
        return await s.get(Profile, user.id)  # type: ignore[return-value]


# ---------- declaring identity ----------


async def test_declare_then_admin_approves(client, freeze_time):
    freeze_time(NOW)
    user, admin = await make_user(dob=DOB), await make_user(role=Role.admin)
    r = await client.post(
        "/api/v1/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
    )
    assert r.status_code == 201 and r.json()["status"] == "pending"
    queue = (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json()
    assert (
        len(queue) == 1
        and queue[0]["declared_dob"] == "1998-01-01"
        and queue[0]["full_name"].startswith("User")
    )
    ok = await client.post(
        f"/api/v1/admin/verifications/{queue[0]['id']}/approve", headers=auth(admin)
    )
    assert ok.status_code == 200 and ok.json()["status"] == "verified"
    assert (await profile_of(user)).verification_status == VerificationStatus.verified
    assert (await client.get("/api/v1/verification/status", headers=auth(user))).json()[
        "status"
    ] == "verified"
    async with SessionLocal() as s:  # the approval was audited
        log = (await s.scalars(select(AuditLog))).one()
        assert (log.action, log.actor_id, log.target_type, log.target_id) == (
            "verification.approve",
            admin.id,
            "user",
            str(user.id),
        )
    assert (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json() == []


async def test_the_declared_date_must_match_the_account_and_only_one_request_at_a_time(
    client, freeze_time
):
    freeze_time(NOW)
    user = await make_user(dob=DOB)
    wrong = await client.post(
        "/api/v1/verification/declare", headers=auth(user), json={"dob": "1990-05-05"}
    )
    assert (
        wrong.status_code == 422
        and wrong.json()["code"] == "dob_mismatch"
        and "dob" in wrong.json()["fields"]
    )
    assert (
        await client.post(
            "/api/v1/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
        )
    ).status_code == 201
    again = await client.post(
        "/api/v1/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
    )
    assert again.status_code == 409 and again.json()["code"] == "already_pending"
    assert (
        await client.post("/api/v1/verification/declare", json={"dob": "1998-01-01"})
    ).status_code == 401


async def test_a_rejection_needs_a_reason_is_shown_and_allows_trying_again(client, freeze_time):
    freeze_time(NOW)
    user, admin = await make_user(dob=DOB), await make_user(role=Role.admin)
    await client.post(
        "/api/v1/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
    )
    vid = (await client.get("/api/v1/admin/verifications", headers=auth(admin))).json()[0]["id"]
    assert (
        await client.post(
            f"/api/v1/admin/verifications/{vid}/reject", headers=auth(admin), json={"reason": "no"}
        )
    ).status_code == 422
    r = await client.post(
        f"/api/v1/admin/verifications/{vid}/reject",
        headers=auth(admin),
        json={"reason": "Details do not match"},
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    shown = (await client.get("/api/v1/verification/status", headers=auth(user))).json()
    assert shown["status"] == "rejected" and shown["reason"] == "Details do not match"
    assert (
        await client.post(
            "/api/v1/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
        )
    ).status_code == 201
    again = await client.post(f"/api/v1/admin/verifications/{vid}/approve", headers=auth(admin))
    assert again.status_code == 409 and again.json()["code"] == "already_decided"


async def test_an_admin_cannot_verify_a_minor_and_a_verified_user_cannot_redeclare(
    client, freeze_time
):
    freeze_time(NOW)
    minor, admin = await make_user(dob=date(2010, 1, 1)), await make_user(role=Role.admin)
    async with SessionLocal() as s:
        v = Verification(user_id=minor.id, declared_dob=date(2010, 1, 1))
        s.add(v)
        await s.commit()
        vid = v.id
    r = await client.post(f"/api/v1/admin/verifications/{vid}/approve", headers=auth(admin))
    assert r.status_code == 409 and r.json()["code"] == "underage"
    done = await make_user(dob=DOB, verified=True)
    again = await client.post(
        "/api/v1/verification/declare", headers=auth(done), json={"dob": "1998-01-01"}
    )
    assert again.status_code == 409 and again.json()["code"] == "already_verified"


async def test_only_admins_see_or_decide_verifications(client, freeze_time):
    freeze_time(NOW)
    user = await make_user(dob=DOB)
    await client.post(
        "/api/v1/verification/declare", headers=auth(user), json={"dob": "1998-01-01"}
    )
    async with SessionLocal() as s:
        vid = (await s.scalars(select(Verification.id))).one()
    assert (await client.get("/api/v1/admin/verifications", headers=auth(user))).status_code == 403
    assert (
        await client.post(f"/api/v1/admin/verifications/{vid}/approve", headers=auth(user))
    ).status_code == 403
    assert (await client.get("/api/v1/admin/verifications")).status_code == 401


# ---------- phone codes ----------

PHONE = "+919876543210"


async def request_code(client, user, number=PHONE):
    return await client.post("/api/v1/auth/otp/request", headers=auth(user), json={"phone": number})


async def verify(client, user, code, number=PHONE):
    return await client.post(
        "/api/v1/auth/otp/verify", headers=auth(user), json={"phone": number, "code": code}
    )


async def test_a_code_verifies_the_phone_once(client, sms, freeze_time):
    freeze_time(NOW)
    user = await make_user()
    assert (await request_code(client, user)).status_code == 204
    (number, code) = sms[0]
    assert number == PHONE and len(code) == 6 and code.isdigit()
    async with SessionLocal() as s:  # only a hash is stored
        assert code not in (await s.scalars(select(OtpCode.code_hash))).one()
    ok = await verify(client, user, code)
    assert ok.status_code == 200 and ok.json()["phone_verified"] is True
    async with SessionLocal() as s:
        u = await s.get(User, user.id)
        assert u.phone == PHONE and u.phone_verified_at == NOW  # type: ignore[union-attr]
    again = await verify(client, user, code)  # a code works once
    assert again.status_code == 400 and again.json()["code"] == "invalid_code"


async def test_wrong_codes_are_counted_and_lock_after_five(client, sms, freeze_time):
    freeze_time(NOW)
    user = await make_user()
    await request_code(client, user)
    right = sms[0][1]
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(5):
        r = await verify(client, user, wrong)
        assert r.status_code == 400 and r.json()["code"] == "invalid_code"
    locked = await verify(client, user, right)  # even the right code is refused now
    assert locked.status_code == 429 and locked.json()["code"] == "too_many_attempts"
    async with SessionLocal() as s:
        assert (await s.get(User, user.id)).phone_verified_at is None  # type: ignore[union-attr]
    freeze_time(NOW + timedelta(seconds=1))  # real codes never share a timestamp; frozen ones would
    assert (await request_code(client, user)).status_code == 204  # a fresh code starts over
    assert (await verify(client, user, sms[1][1])).status_code == 200


async def test_a_code_expires_after_five_minutes(client, sms, freeze_time):
    freeze_time(NOW)
    user = await make_user()
    await request_code(client, user)
    freeze_time(NOW + timedelta(minutes=5, seconds=1))
    r = await verify(client, user, sms[0][1])
    assert r.status_code == 400 and r.json()["code"] == "code_expired"
    freeze_time(NOW + timedelta(minutes=4, seconds=59))
    assert (await verify(client, user, sms[0][1])).status_code == 200


async def test_code_requests_are_limited_per_number_per_hour(client, sms, freeze_time):
    freeze_time(NOW)
    user = await make_user()
    for _ in range(3):
        assert (await request_code(client, user)).status_code == 204
    r = await request_code(client, user)
    assert r.status_code == 429 and r.json()["code"] == "otp_rate_limited"
    freeze_time(NOW + timedelta(hours=1, seconds=1))
    assert (await request_code(client, user)).status_code == 204


async def test_phone_number_rules(client, sms, freeze_time):
    freeze_time(NOW)
    user, other = await make_user(), await make_user()
    for bad in ("12345", "9876543210", "+0123456789", "+91 98765 43210", "abc"):
        r = await request_code(client, user, bad)
        assert r.status_code == 422, bad
    assert (await verify(client, user, "123456")).json()[
        "code"
    ] == "invalid_code"  # no code was requested
    await request_code(client, user)
    await verify(client, user, sms[0][1])
    taken = await request_code(client, other)  # the number now belongs to the first user
    assert taken.status_code == 409 and taken.json()["code"] == "phone_in_use"
    stolen = await verify(client, other, sms[0][1])  # and their code is useless to anyone else
    assert stolen.status_code == 400
    assert (
        await request_code(client, user)
    ).status_code == 204  # the owner may re-verify their own number


async def test_dev_code_setting_fixes_the_code_in_dev_only(client, sms, freeze_time, monkeypatch):
    freeze_time(NOW)
    monkeypatch.setattr(get_settings(), "otp_dev_code", "424242")
    user = await make_user()
    await request_code(client, user)
    assert sms[0][1] == "424242"
    assert (await verify(client, user, "424242")).status_code == 200


# ---------- the gates ----------


async def test_booking_gate_says_exactly_what_is_missing(client, gates):
    unverified = await make_user()
    r = await client.post(
        "/api/v1/host/onboard",
        headers=auth(unverified),
        json={"payout_handle": "asha@okbank", "agreement": True},
    )
    assert r.status_code == 403 and r.json()["code"] == "not_verified"
    assert set(r.json()["fields"]) == {"email", "identity", "phone"}
    no_phone = await make_user(verified=True)
    r = await client.post(
        "/api/v1/host/onboard",
        headers=auth(no_phone),
        json={"payout_handle": "asha@okbank", "agreement": True},
    )
    assert set(r.json()["fields"]) == {"phone"}
    no_email = await make_user(verified=True, phone_verified=True)
    async with SessionLocal() as s:
        (await s.get(User, no_email.id)).email_verified_at = None
        await s.commit()
    r = await client.post(
        "/api/v1/host/onboard",
        headers=auth(no_email),
        json={"payout_handle": "asha@okbank", "agreement": True},
    )
    assert set(r.json()["fields"]) == {"email"}  # an email nobody confirmed stops booking too


async def test_an_underage_account_is_blocked_by_the_gate(client, gates, freeze_time):
    freeze_time(NOW)
    kid = await make_user(dob=date(2010, 1, 1), verified=True, phone_verified=True)
    r = await client.post(
        "/api/v1/host/onboard",
        headers=auth(kid),
        json={"payout_handle": "kid@okbank", "agreement": True},
    )
    assert r.status_code == 403 and r.json()["code"] == "underage"


async def test_onboarding_turns_a_verified_person_into_a_host(client, gates):
    user = await make_user(verified=True, phone_verified=True)
    denied = await client.get(
        "/api/v1/host/parties", headers=auth(user)
    )  # verified but not onboarded
    assert denied.status_code == 403 and denied.json()["code"] == "not_host"
    for bad in (
        {"payout_handle": "not-a-upi", "agreement": True},
        {"payout_handle": "asha@okbank", "agreement": False},
        {"payout_handle": "a", "agreement": True},
    ):
        assert (
            await client.post("/api/v1/host/onboard", headers=auth(user), json=bad)
        ).status_code == 422, bad
    ok = await client.post(
        "/api/v1/host/onboard",
        headers=auth(user),
        json={"payout_handle": "asha@okbank", "agreement": True},
    )
    assert ok.status_code == 201
    async with SessionLocal() as s:
        account = await s.get(HostAccount, user.id)
        assert account.payout_handle == "asha@okbank" and account.agreement_at is not None  # type: ignore[union-attr]
        assert (await s.get(Profile, user.id)).is_host is True  # type: ignore[union-attr]
        first_agreement = account.agreement_at  # type: ignore[union-attr]
    assert (await client.get("/api/v1/host/parties", headers=auth(user))).status_code == 200
    again = await client.post(
        "/api/v1/host/onboard",
        headers=auth(user),
        json={"payout_handle": "new@okbank", "agreement": True},
    )
    assert again.status_code == 201
    async with SessionLocal() as s:
        account = await s.get(HostAccount, user.id)
        assert account.payout_handle == "new@okbank" and account.agreement_at == first_agreement  # type: ignore[union-attr]


async def test_every_host_endpoint_is_behind_the_gate(client, gates):
    user = await make_user(
        verified=True, phone_verified=True
    )  # a verified guest who never onboarded
    pid = uuid.uuid4()
    calls = [
        client.get("/api/v1/host/parties", headers=auth(user)),
        client.post("/api/v1/host/parties", headers=auth(user), json={"title": "x"}),
        client.get(f"/api/v1/host/parties/{pid}", headers=auth(user)),
        client.post(
            f"/api/v1/host/parties/{pid}/repeat",
            headers=auth(user),
            json={"every": "weekly", "count": 1},
        ),
        client.post(
            f"/api/v1/host/parties/{pid}/announcements", headers=auth(user), json={"text": "hello"}
        ),
        client.post(
            f"/api/v1/host/parties/{pid}/cohosts", headers=auth(user), json={"username": "x"}
        ),
        client.get("/api/v1/host/earnings", headers=auth(user)),
        client.post(
            f"/api/v1/host/parties/{pid}/cancel", headers=auth(user), json={"reason": "no reason"}
        ),
        client.get("/api/v1/host/dashboard", headers=auth(user)),
        client.get(f"/api/v1/host/parties/{pid}/reviewable-guests", headers=auth(user)),
    ]
    for c in calls:
        r = await c
        assert r.status_code == 403 and r.json()["code"] == "not_host", r.text
    # The door (guest list, scanning) is open to an invited co-host, so it is gated by being
    # verified AND on the party's team: a stranger learns nothing about whether a party exists.
    for call in (
        client.post(
            "/api/v1/host/checkin", headers=auth(user), json={"token": f"{pid}.{'0' * 32}"}
        ),
        client.get(f"/api/v1/host/parties/{pid}/guests", headers=auth(user)),
        client.get(f"/api/v1/host/parties/{pid}/guests.csv", headers=auth(user)),
    ):
        r = await call
        assert r.status_code in (400, 404), r.text


async def test_the_gates_are_off_in_the_test_suite_by_default(client):
    user = await make_user()  # not verified, not onboarded
    await make_party(user)
    assert (await client.get("/api/v1/host/parties", headers=auth(user))).status_code == 200
