from datetime import UTC, datetime, timedelta

from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import PASSWORD, auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.enums import (
    BookingStatus,
    PartyStatus,
    PayoutStatus,
    ProfileStatus,
    VerificationStatus,
)
from app.models.host_account import HostAccount
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.user import RefreshToken, User
from app.models.verification import Verification

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
URL = "/api/v1/me/delete"


async def delete(client, user, password=PASSWORD):
    return await client.post(URL, headers=auth(user), json={"password": password})


async def test_deleting_erases_the_person_and_ends_every_session(client, freeze_time):
    freeze_time(NOW)
    user = await make_user(email="leaving@example.com", phone_verified=True)
    login = await client.post(
        "/api/v1/auth/login", json={"email": "leaving@example.com", "password": PASSWORD}
    )
    async with SessionLocal() as s:
        s.add(
            Verification(
                user_id=user.id, declared_dob=NOW.date(), status=VerificationStatus.verified,
                face_embedding=[0.1] * 128,
            )
        )  # fmt: skip
        s.add(HostAccount(user_id=user.id, payout_handle="me@bank"))
        await s.commit()
    r = await delete(client, user)
    assert r.status_code == 204
    async with SessionLocal() as s:
        u = await s.get(User, user.id)
        p = await s.get(Profile, user.id)
        assert u and p
        assert u.email.endswith("@deleted.invalid") and u.phone is None
        assert p.full_name == "Deleted user" and p.username.startswith("deleted_")
        assert p.status == ProfileStatus.deleted and p.bio == "" and not p.is_host
        assert (
            await s.scalars(select(Verification.face_embedding))
        ).one() is None  # signature erased
        assert (await s.get(HostAccount, user.id)).payout_handle is None  # type: ignore[union-attr]
        assert (await s.scalars(select(RefreshToken.revoked_at))).all()[0] is not None
    assert (
        await client.post(
            "/api/v1/auth/login", json={"email": "leaving@example.com", "password": PASSWORD}
        )
    ).status_code == 401
    refresh = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login.json()["refresh_token"]}
    )
    assert refresh.status_code == 401
    assert (await client.get("/api/v1/me", headers=auth(user))).status_code == 401
    assert (await client.get("/api/v1/u/" + p.username)).status_code == 404


async def test_the_password_is_required(client):
    user = await make_user()
    r = await delete(client, user, "not-my-password")
    assert r.status_code == 403 and r.json()["code"] == "wrong_password"
    assert (await client.get("/api/v1/me", headers=auth(user))).status_code == 200
    assert (await client.post(URL, json={"password": PASSWORD})).status_code == 401


async def test_nothing_is_deleted_while_something_is_in_flight(client, freeze_time):
    freeze_time(NOW)
    guest, host = await make_user(), await make_user()
    coming = await make_party(host, start_at=NOW + timedelta(days=2))
    await make_booking(coming, guest, status=BookingStatus.confirmed)
    r = await delete(client, guest)
    assert r.status_code == 409 and r.json()["code"] == "has_active_bookings"
    r = await delete(client, host)
    assert r.status_code == 409 and r.json()["code"] == "has_active_parties"
    recent = await make_user()
    await make_party(
        recent, status=PartyStatus.completed, start_at=NOW - timedelta(days=2),
        end_at=NOW - timedelta(days=1, hours=20),
    )  # fmt: skip
    assert (await delete(client, recent)).json()["code"] == "has_active_parties"  # money settling
    unpaid = await make_user()
    old = await make_party(
        unpaid, status=PartyStatus.completed, start_at=NOW - timedelta(days=30),
        end_at=NOW - timedelta(days=29, hours=20),
    )  # fmt: skip
    async with SessionLocal() as s:
        s.add(
            Payout(
                party_id=old.id,
                host_id=unpaid.id,
                amount_paise=1000,
                status=PayoutStatus.held,
                release_after=NOW,
            )
        )
        await s.commit()
    assert (await delete(client, unpaid)).json()["code"] == "has_active_parties"


async def test_a_suspended_person_cannot_delete_their_way_out_of_a_ban(client):
    banned = await make_user(status=ProfileStatus.suspended)
    r = await client.post(URL, headers=auth(banned), json={"password": PASSWORD})
    assert r.status_code == 403  # a suspended account is refused at the door


async def test_a_deleted_hosts_old_party_page_no_longer_names_them(client, freeze_time):
    freeze_time(NOW)
    host = await make_user()
    party = await make_party(
        host, status=PartyStatus.completed, start_at=NOW - timedelta(days=40),
        end_at=NOW - timedelta(days=39, hours=20),
    )  # fmt: skip
    assert (await client.get(f"/api/v1/parties/{party.slug}")).status_code == 200
    assert (await delete(client, host)).status_code == 204
    assert (await client.get(f"/api/v1/parties/{party.slug}")).status_code == 404


async def test_emails_still_waiting_are_not_sent_after_deleting(client, freeze_time):
    """Regression: queued emails kept the real address and went out after the account was gone."""
    from app.models.email import EmailOutbox
    from app.services import mailer

    freeze_time(NOW)
    user = await make_user(email="gone@example.com", verified=True)
    other = await make_user(email="stays@example.com", verified=True)
    async with SessionLocal() as s:
        for who in (user, other):
            await mailer.queue_email(
                s, to=who.email, subject="Hi", heading="Hi", paragraphs=["x"], user_id=who.id
            )
        await s.commit()
    assert (await delete(client, user)).status_code == 204
    async with SessionLocal() as s:
        assert list(await s.scalars(select(EmailOutbox.to_email))) == ["stays@example.com"]
        gone = await s.get(User, user.id)
        assert gone is not None and gone.email_verified_at is None and not gone.email_notifications
