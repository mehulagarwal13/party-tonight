"""E-consent: what is shown is what is stored, signing is idempotent, and the gates really close."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from factories.bookings import make_booking
from factories.parties import make_party
from factories.users import auth, make_user
from sqlalchemy import func, select
from test_parties import API as HOST_API
from test_parties import complete_draft

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.audit import AuditLog
from app.models.consent import ConsentKind, ConsentRecord
from app.models.enums import BookingStatus, Role
from app.models.host_account import HostAccount
from app.models.party import Party, TicketTier
from app.models.user import User
from app.services import legal_docs

V1 = "/api/v1"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
UA = "ConsentTest/1.0 (iPhone)"
TERMS, AGREEMENT = ConsentKind.terms, ConsentKind.host_agreement
DECLARATION, WAIVER = ConsentKind.host_party_declaration, ConsentKind.guest_party_waiver


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


@pytest.fixture
def consent_on(monkeypatch):
    """The suite runs with consent checks off; these tests switch them on."""
    monkeypatch.setattr(get_settings(), "enforce_consent", True)


async def doc(client, user, kind, party_id=None):
    url = f"{V1}/legal/documents/{kind.value}" + (f"?party_id={party_id}" if party_id else "")
    r = await client.get(url, headers=auth(user))
    assert r.status_code == 200, r.text
    return r.json()


def body_for(d, name, **over):
    """A valid signing request for a document: every box ticked, a choice made."""
    out = {
        "kind": d["kind"], "party_id": d["party_id"], "version": d["version"],
        "text_sha256": d["sha256"], "signed_name": name,
        "acknowledged": {f["key"]: True for f in d["fields"] if f["type"] == "check"},
        "choices": {f["key"]: f["options"][0]["value"] for f in d["fields"] if f["type"] == "choice"},
    }  # fmt: skip
    return {**out, **over}


async def sign(client, user, kind, party_id=None, name=None, headers=None, **over):
    d = await doc(client, user, kind, party_id)
    name = name or "Meera Shah"
    return await client.post(
        f"{V1}/consents", headers={**auth(user), **(headers or {})}, json=body_for(d, name, **over)
    )


async def sign_all(client, user, party_id, kinds=(TERMS, WAIVER)):
    for k in kinds:
        r = await sign(client, user, k, party_id if k in legal_docs.PARTY_KINDS else None)
        assert r.status_code == 201, r.text


async def guest_and_party(**kw):
    host = await make_user(username="hosty", full_name="Hosty McHost", is_host=True)
    guest = await make_user(username="meera", full_name="Meera Shah")
    party = await make_party(host, start_at=NOW + timedelta(days=5), **kw)
    return host, guest, party


async def tier_id(party):
    async with SessionLocal() as s:
        return (await s.scalars(select(TicketTier).where(TicketTier.party_id == party.id))).one().id


async def count_records():
    async with SessionLocal() as s:
        return await s.scalar(select(func.count()).select_from(ConsentRecord))


# ---------- the document ----------


async def test_the_waiver_is_filled_in_from_the_party_and_the_refund_engine(client):
    host, guest, party = await guest_and_party(alcohol=legal_docs.AlcoholPolicy.byob)
    d = await doc(client, guest, WAIVER, party.id)
    assert d["version"] == legal_docs.version_of(WAIVER) and len(d["sha256"]) == 64
    text = d["text"]
    assert party.title in text and "Hauz Khas, South Delhi" in text and "Hosty (@hosty)" in text
    assert "McHost" not in text  # a host's surname is never public
    assert "bring-your-own" in text and "12 Secret Lane" not in text  # no exact address
    assert "100% of the ticket price back if I cancel 72 hours or more" in text  # moderate policy
    assert "50% from 72 to 24 hours" in text
    assert d["signed"] is False


async def test_documents_need_sign_in_and_the_right_party(client):
    host, guest, party = await guest_and_party()
    assert (await client.get(f"{V1}/legal/documents/terms")).status_code == 401
    r = await client.get(f"{V1}/legal/documents/guest_party_waiver", headers=auth(guest))
    assert r.status_code == 422  # a party document needs a party
    r = await client.get(f"{V1}/legal/documents/terms?party_id={party.id}", headers=auth(guest))
    assert r.status_code == 422
    # a draft declaration is the host's alone
    r = await client.get(
        f"{V1}/legal/documents/host_party_declaration?party_id={party.id}", headers=auth(guest)
    )
    assert r.status_code == 404


# ---------- signing ----------


async def test_the_stored_text_is_exactly_what_was_shown(client):
    _, guest, party = await guest_and_party()
    d = await doc(client, guest, WAIVER, party.id)
    r = await client.post(f"{V1}/consents", headers=auth(guest), json=body_for(d, "Meera Shah"))
    assert r.status_code == 201 and r.json()["text"] == d["text"]
    async with SessionLocal() as s:
        rec = (await s.scalars(select(ConsentRecord))).one()
    assert rec.text == d["text"] and rec.text_sha256 == d["sha256"] and rec.version == d["version"]
    assert rec.answers["choices"] == {"photo_consent": "allow"}
    assert (await doc(client, guest, WAIVER, party.id))["signed"] is True


async def test_ip_and_browser_come_from_the_server_not_the_body(client):
    _, guest, party = await guest_and_party()
    r = await sign(
        client, guest, WAIVER, party.id, headers={"User-Agent": UA}, ip="9.9.9.9", user_agent="x"
    )
    assert r.status_code == 201, r.text  # unknown body fields are ignored
    async with SessionLocal() as s:
        rec = (await s.scalars(select(ConsentRecord))).one()
    assert rec.user_agent == UA and rec.ip and rec.ip != "9.9.9.9"
    assert rec.accepted_at == NOW


async def test_signing_twice_makes_one_record(client):
    _, guest, party = await guest_and_party()
    a = await sign(client, guest, WAIVER, party.id)
    b = await sign(client, guest, WAIVER, party.id, name="someone else")  # already signed: no-op
    assert a.status_code == b.status_code == 201 and a.json()["id"] == b.json()["id"]
    assert await count_records() == 1


async def test_the_database_refuses_a_second_signature_of_the_same_text(client):
    _, guest, party = await guest_and_party()
    await sign(client, guest, WAIVER, party.id)
    async with SessionLocal() as s:
        rec = (await s.scalars(select(ConsentRecord))).one()
        s.add(
            ConsentRecord(
                user_id=rec.user_id,
                kind=rec.kind,
                version=rec.version,
                text=rec.text,
                text_sha256=rec.text_sha256,
                party_id=rec.party_id,
                signed_name="x",
                accepted_at=NOW,
            )  # fmt: skip
        )
        with pytest.raises(Exception, match="UNIQUE|unique"):
            await s.commit()


async def test_a_global_document_is_unique_too(client):
    guest = await make_user(full_name="Meera Shah")
    await sign(client, guest, TERMS)
    await sign(client, guest, TERMS)
    assert await count_records() == 1


async def test_records_cannot_be_edited_or_deleted(client):
    _, guest, party = await guest_and_party()
    await sign(client, guest, WAIVER, party.id)
    async with SessionLocal() as s:
        rec = (await s.scalars(select(ConsentRecord))).one()
        rec.signed_name = "Forged"
        with pytest.raises(ValueError, match="append-only"):
            await s.flush()
    async with SessionLocal() as s:
        rec = (await s.scalars(select(ConsentRecord))).one()
        await s.delete(rec)
        with pytest.raises(ValueError, match="append-only"):
            await s.flush()


async def test_the_typed_name_must_match_the_account_loosely(client):
    _, guest, party = await guest_and_party()
    r = await sign(client, guest, WAIVER, party.id, name="Meera Sharma")
    assert r.status_code == 422 and r.json()["code"] == "name_mismatch"
    assert await count_records() == 0
    r = await sign(client, guest, WAIVER, party.id, name="  mEERA    shah ")
    assert r.status_code == 201 and r.json()["signed_name"] == "mEERA    shah"


async def test_a_stale_version_or_a_tampered_hash_is_refused(client):
    _, guest, party = await guest_and_party()
    r = await sign(client, guest, WAIVER, party.id, version="2020-01-01.1")
    assert r.status_code == 409 and r.json()["code"] == "stale_document"
    r = await sign(client, guest, WAIVER, party.id, text_sha256="0" * 64)
    assert r.status_code == 409 and r.json()["code"] == "stale_document"
    assert await count_records() == 0


async def test_every_box_must_be_ticked_and_the_choice_made(client):
    _, guest, party = await guest_and_party()
    d = await doc(client, guest, WAIVER, party.id)
    ticks = {f["key"]: True for f in d["fields"] if f["type"] == "check"}
    ticks["id_check"] = False
    r = await client.post(
        f"{V1}/consents", headers=auth(guest), json=body_for(d, "Meera Shah", acknowledged=ticks)
    )
    assert r.status_code == 422 and r.json()["code"] == "ack_required"
    assert set(r.json()["fields"]) == {"id_check"}
    r = await client.post(
        f"{V1}/consents", headers=auth(guest), json=body_for(d, "Meera Shah", choices={})
    )
    assert r.status_code == 422 and "photo_consent" in r.json()["fields"]
    r = await client.post(
        f"{V1}/consents",
        headers=auth(guest),
        json=body_for(d, "Meera Shah", choices={"photo_consent": "maybe"}),
    )
    assert r.status_code == 422
    assert await count_records() == 0


async def test_the_optional_emergency_contact_is_kept(client):
    _, guest, party = await guest_and_party()
    r = await sign(
        client, guest, WAIVER, party.id,
        choices={"photo_consent": "decline", "emergency_contact": "Ravi 9876543210"},
    )  # fmt: skip
    assert r.json()["answers"]["choices"] == {
        "photo_consent": "decline", "emergency_contact": "Ravi 9876543210",
    }  # fmt: skip


async def test_signing_requires_sign_in(client):
    r = await client.post(f"{V1}/consents", json={})
    assert r.status_code == 401


# ---------- terms at signup ----------


async def test_signing_up_writes_a_terms_record_and_keeps_the_old_column(client):
    r = await client.post(
        f"{V1}/auth/register",
        headers={"User-Agent": UA},
        json={
            "email": "asha@example.com", "password": "s3cret-pass", "username": "asha_k",
            "full_name": "Asha Kapoor", "dob": "1999-04-02", "accepted_terms": True,
        },
    )  # fmt: skip
    assert r.status_code == 201, r.text
    async with SessionLocal() as s:
        rec = (await s.scalars(select(ConsentRecord))).one()
        user = (await s.scalars(select(User))).one()
    assert rec.kind == TERMS and rec.signed_name == "Asha Kapoor" and rec.user_agent == UA
    assert rec.version == legal_docs.version_of(TERMS) and rec.ip
    assert user.terms_accepted_at == NOW
    assert "Terms of Service" in rec.text


# ---------- enforcement: the guest ----------


async def test_a_guest_cannot_book_without_the_terms_and_the_waiver(client, consent_on):
    _, guest, party = await guest_and_party()
    book = {"tier_id": str(await tier_id(party)), "quantity": 1}
    r = await client.post(f"{V1}/bookings", headers=auth(guest), json=book)
    assert r.status_code == 409 and r.json()["code"] == "consent_required"
    assert r.json()["fields"] == {"kind": "terms", "party_id": ""}
    await sign(client, guest, TERMS)
    r = await client.post(f"{V1}/bookings", headers=auth(guest), json=book)
    assert r.status_code == 409 and r.json()["fields"] == {
        "kind": "guest_party_waiver", "party_id": str(party.id),
    }  # fmt: skip
    await sign(client, guest, WAIVER, party.id)
    assert (await client.post(f"{V1}/bookings", headers=auth(guest), json=book)).status_code == 201


async def test_a_waiver_for_one_party_does_not_open_another(client, consent_on):
    host, guest, party = await guest_and_party()
    other = await make_party(host, start_at=NOW + timedelta(days=6))
    await sign_all(client, guest, party.id)
    r = await client.post(
        f"{V1}/bookings",
        headers=auth(guest),
        json={"tier_id": str(await tier_id(other)), "quantity": 1},
    )
    assert r.status_code == 409 and r.json()["fields"]["party_id"] == str(other.id)


async def test_payment_is_gated_too(client, consent_on):
    _, guest, party = await guest_and_party()
    booking = await make_booking(
        party,
        guest,
        status=BookingStatus.pending_payment,
        hold_expires_at=NOW + timedelta(minutes=9),
    )
    r = await client.post(f"{V1}/bookings/{booking.id}/pay", headers=auth(guest))
    assert r.status_code == 409 and r.json()["code"] == "consent_required"
    await sign_all(client, guest, party.id)
    assert (
        await client.post(f"{V1}/bookings/{booking.id}/pay", headers=auth(guest))
    ).status_code == 200


async def test_joining_a_waitlist_needs_the_waiver(client, consent_on):
    host, guest, party = await guest_and_party(capacity=1, tiers=[("Regular", 0, 1, 1)])
    body = {"tier_id": str(await tier_id(party)), "quantity": 1}
    r = await client.post(f"{V1}/parties/{party.id}/waitlist", headers=auth(guest), json=body)
    assert r.status_code == 409 and r.json()["code"] == "consent_required"
    await sign_all(client, guest, party.id)
    r = await client.post(f"{V1}/parties/{party.id}/waitlist", headers=auth(guest), json=body)
    assert r.status_code == 201


async def test_a_version_bump_forces_everyone_to_sign_again(client, consent_on, monkeypatch):
    _, guest, party = await guest_and_party()
    await sign_all(client, guest, party.id)
    book = {"tier_id": str(await tier_id(party)), "quantity": 1}
    old = legal_docs.DOCS[WAIVER]
    monkeypatch.setitem(legal_docs.DOCS, WAIVER, ("2027-01-01.1", *old[1:]))
    assert (await doc(client, guest, WAIVER, party.id))["signed"] is False
    r = await client.post(f"{V1}/bookings", headers=auth(guest), json=book)
    assert r.status_code == 409 and r.json()["fields"]["kind"] == "guest_party_waiver"
    assert (await sign(client, guest, WAIVER, party.id)).status_code == 201
    assert (await client.post(f"{V1}/bookings", headers=auth(guest), json=book)).status_code == 201
    assert await count_records() == 3  # the first waiver is kept, with the old words


async def test_changed_house_rules_need_a_fresh_signature(client, consent_on):
    _, guest, party = await guest_and_party()
    await sign_all(client, guest, party.id)
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).rules = ["No shoes indoors"]  # type: ignore[union-attr]
        await s.commit()
    d = await doc(client, guest, WAIVER, party.id)
    assert d["signed"] is False and "No shoes indoors" in d["text"]
    await sign(client, guest, WAIVER, party.id)
    assert await count_records() == 3


# ---------- enforcement: the host ----------


async def test_a_listing_cannot_be_submitted_without_signing(client, consent_on):
    host = await make_user(full_name="Hosty McHost")
    start = NOW + timedelta(days=5)
    pid = await complete_draft(
        client, host, start_at=start.isoformat(), end_at=(start + timedelta(hours=4)).isoformat()
    )
    send = lambda: client.post(  # noqa: E731
        f"{HOST_API}/{pid}/submit", headers=auth(host), json={"declarations": True}
    )
    for expected in (TERMS, AGREEMENT, DECLARATION):
        r = await send()
        assert r.status_code == 409 and r.json()["code"] == "consent_required", r.text
        assert r.json()["fields"]["kind"] == expected.value
        party_id = pid if expected == DECLARATION else None
        assert r.json()["fields"]["party_id"] == (party_id or "")
        s = await sign(client, host, expected, party_id, name="Hosty McHost")
        assert s.status_code == 201, s.text
    assert (await send()).status_code == 200


async def test_validation_errors_come_before_the_signing_prompt(client, consent_on):
    host = await make_user()
    pid = (await client.post(HOST_API, headers=auth(host), json={"title": "Bare"})).json()["id"]
    r = await client.post(
        f"{HOST_API}/{pid}/submit", headers=auth(host), json={"declarations": True}
    )
    assert r.status_code == 422 and r.json()["code"] == "incomplete_listing"


async def test_signing_the_host_agreement_keeps_agreement_at_in_step(client):
    host = await make_user(full_name="Hosty McHost", is_host=True)
    async with SessionLocal() as s:
        s.add(HostAccount(user_id=host.id, payout_handle="h@bank"))
        await s.commit()
    assert (await sign(client, host, AGREEMENT, name="Hosty McHost")).status_code == 201
    async with SessionLocal() as s:
        assert (await s.get(HostAccount, host.id)).agreement_at == NOW  # type: ignore[union-attr]
    # no account yet: signing does not create a host
    other = await make_user(full_name="Other Person")
    await sign(client, other, AGREEMENT, name="Other Person")
    async with SessionLocal() as s:
        assert await s.get(HostAccount, other.id) is None


async def test_nobody_else_can_sign_a_hosts_declaration(client):
    host, guest, party = await guest_and_party()
    d = await doc(client, host, DECLARATION, party.id)
    r = await client.post(f"{V1}/consents", headers=auth(guest), json=body_for(d, "Meera Shah"))
    assert r.status_code == 404


async def test_switched_off_gates_let_everything_through(client):
    _, guest, party = await guest_and_party()  # the suite default: ENFORCE_CONSENT=false
    book = {"tier_id": str(await tier_id(party)), "quantity": 1}
    assert (await client.post(f"{V1}/bookings", headers=auth(guest), json=book)).status_code == 201


# ---------- reading ----------


async def test_my_agreements_list_newest_first_with_a_printable_page(client, freeze_time):
    _, guest, party = await guest_and_party()
    freeze_time(NOW)
    await sign(client, guest, TERMS)
    freeze_time(NOW + timedelta(hours=1))
    await sign(client, guest, WAIVER, party.id)
    rows = (await client.get(f"{V1}/me/consents", headers=auth(guest))).json()
    assert [r["kind"] for r in rows] == ["guest_party_waiver", "terms"]
    assert rows[0]["party_title"] == party.title and rows[0]["text"] and rows[0]["sha256"]
    page = await client.get(f"{V1}/me/consents/{rows[0]['id']}/document", headers=auth(guest))
    assert page.status_code == 200 and rows[0]["sha256"] in page.text
    assert "text/html" in page.headers["content-type"] and "Meera Shah" in page.text
    stranger = await make_user()
    r = await client.get(f"{V1}/me/consents/{rows[0]['id']}/document", headers=auth(stranger))
    assert r.status_code == 404
    assert (await client.get(f"{V1}/me/consents", headers=auth(stranger))).json() == []


async def test_the_printable_page_escapes_what_it_prints(client):
    _, guest, party = await guest_and_party()
    async with SessionLocal() as s:
        (await s.get(Party, party.id)).rules = ["<script>alert(1)</script>"]  # type: ignore[union-attr]
        await s.commit()
    r = await sign(client, guest, WAIVER, party.id)
    page = await client.get(f"{V1}/me/consents/{r.json()['id']}/document", headers=auth(guest))
    assert "<script>" not in page.text and "&lt;script&gt;" in page.text


# ---------- admin ----------


async def test_admin_lookup_by_user_party_and_booking_is_admin_only_and_audited(client):
    host, guest, party = await guest_and_party()
    admin = await make_user(role=Role.admin)
    await sign(client, guest, TERMS, headers={"User-Agent": UA})
    await sign(client, guest, WAIVER, party.id)
    booking = await make_booking(party, guest)
    for who in (guest, host):
        assert (
            await client.get(f"{V1}/admin/consents?user=meera", headers=auth(who))
        ).status_code == 403
    assert (await client.get(f"{V1}/admin/consents?user=meera")).status_code == 401
    assert (await client.get(f"{V1}/admin/consents", headers=auth(admin))).status_code == 422

    by_name = (await client.get(f"{V1}/admin/consents?user=Meera", headers=auth(admin))).json()
    assert len(by_name) == 2
    waiver = next(r for r in by_name if r["kind"] == "guest_party_waiver")
    assert (
        waiver["text"]
        and len(waiver["sha256"]) == 64
        and waiver["ip"]
        and waiver["username"] == "meera"
    )
    terms = next(r for r in by_name if r["kind"] == "terms")
    assert terms["user_agent"] == UA
    by_party = (
        await client.get(f"{V1}/admin/consents?party={party.id}", headers=auth(admin))
    ).json()
    assert [r["kind"] for r in by_party] == ["guest_party_waiver"]
    by_booking = (
        await client.get(f"{V1}/admin/consents?booking={booking.id}", headers=auth(admin))
    ).json()
    assert [r["kind"] for r in by_booking] == ["guest_party_waiver"]
    by_email = await client.get(f"{V1}/admin/consents?user=user1@example.com", headers=auth(admin))
    assert by_email.status_code == 200
    async with SessionLocal() as s:
        audited = (
            await s.scalars(select(AuditLog).where(AuditLog.action == "consent.lookup"))
        ).all()
    assert len(audited) == 4 and audited[0].actor_id == admin.id


# ---------- the website copy ----------


def test_the_legal_pages_name_the_same_version_as_the_server():
    page = Path(__file__).resolve().parents[2] / "web/src/features/legal/pages/Legal.tsx"
    found = re.search(r'LEGAL_VERSION = "([^"]+)"', page.read_text())
    assert found and found.group(1) == legal_docs.version_of(TERMS), (
        "Legal.tsx and legal_docs.py must carry the same version: change both together"
    )


def test_every_kind_renders_and_every_rendered_text_is_hashed_from_what_is_shown():
    for kind in ConsentKind:
        d = legal_docs.render(
            kind, legal_docs.Facts(title="T", host_name="H", area="A", rules=("r",))
        )
        assert d.version in d.text and d.title in d.text
        assert all(f.label in d.text or f.type == "choice" for f in d.fields)
        assert len(d.sha256) == 64
        for heading, _ in d.sections:
            assert heading in d.text
