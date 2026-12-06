"""E-consent: render the text, check the signature, keep the proof. Records are append-only.

A signature is valid when the person is signed in, typed their name (case and spaces ignored),
ticked every required box, and sent the version and hash of the exact text we showed. Time, IP
address and browser come from the server, never from the client. Signing the same text twice
returns the first record.
"""

import html
import uuid
from collections.abc import Sequence
from dataclasses import replace

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.consent import ConsentKind, ConsentRecord
from app.models.enums import PartyStatus
from app.models.host_account import HostAccount
from app.models.party import Party, TicketTier
from app.models.profile import Profile
from app.models.user import User
from app.services.legal_docs import DOCS, PARTY_KINDS, Facts, Rendered, render

Need = tuple[ConsentKind, uuid.UUID | None]


def _norm(name: str) -> str:
    return "".join(name.lower().split())


async def render_for(
    session: AsyncSession,
    user_id: uuid.UUID,
    kind: ConsentKind,
    party_id: uuid.UUID | None,
    *,
    view: bool = False,
) -> Rendered:
    """The document as this person would see it now. `view` also applies the visibility rules
    (a draft declaration is the host's alone, a waiver needs a party on sale)."""
    s = get_settings()
    facts = Facts(company=s.invoice_legal_name, support_email=s.support_email)
    if s.legal_city:
        facts = replace(facts, city=s.legal_city)
    if (kind in PARTY_KINDS) != (party_id is not None):
        raise ApiError(422, "validation_error", "party_id is needed for party documents only.")
    if party_id is not None:
        party = await session.get(Party, party_id)
        if party is None or (
            kind == ConsentKind.host_party_declaration and party.host_id != user_id
        ):
            raise ApiError(404, "not_found", "Party not found.")
        if view and kind == ConsentKind.guest_party_waiver and party.status != PartyStatus.live:
            raise ApiError(404, "not_found", "This party is not open for booking.")
        host = await session.get(Profile, party.host_id)
        assert host is not None
        price = await session.scalar(
            select(func.min(TicketTier.price_paise)).where(TicketTier.party_id == party.id)
        )
        facts = replace(
            facts, title=party.title, starts=party.start_at, ends=party.end_at,
            area=party.area_label or "", alcohol=party.alcohol_policy, min_age=party.min_age,
            capacity=party.capacity, rules=tuple(party.rules or ()),
            host_name=host.full_name if kind == ConsentKind.host_party_declaration
            else f"{host.full_name.split()[0]} (@{host.username})",  # a surname is never public
            cancellation=party.cancellation_policy, price_from_paise=price,
            venue=party.venue_type, food=party.food,
        )  # fmt: skip
    return render(kind, facts)


async def _signed(
    session: AsyncSession, user_id: uuid.UUID, doc: Rendered, party_id: uuid.UUID | None
) -> ConsentRecord | None:
    return await session.scalar(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user_id,
            ConsentRecord.kind == doc.kind,
            ConsentRecord.version == doc.version,
            ConsentRecord.text_sha256 == doc.sha256,
            ConsentRecord.party_id.is_(None)
            if party_id is None
            else ConsentRecord.party_id == party_id,
        )
    )


async def document(
    session: AsyncSession, user_id: uuid.UUID, kind: ConsentKind, party_id: uuid.UUID | None
) -> tuple[Rendered, bool]:
    doc = await render_for(session, user_id, kind, party_id, view=True)
    return doc, await _signed(session, user_id, doc, party_id) is not None


async def require_consents(
    session: AsyncSession, user_id: uuid.UUID, needs: Sequence[Need]
) -> None:
    """409 `consent_required` (naming the document) for the first one not signed in its current
    version. The web opens the signing sheet on that answer. Off only in tests (ENFORCE_CONSENT)."""
    if not get_settings().enforce_consent:
        return
    for kind, party_id in needs:
        doc = await render_for(session, user_id, kind, party_id)
        if await _signed(session, user_id, doc, party_id) is None:
            raise ApiError(
                409, "consent_required", f"Please read and sign the {doc.title} to continue.",
                {"kind": kind.value, "party_id": str(party_id) if party_id else ""},
            )  # fmt: skip


def _answers(
    doc: Rendered, acknowledged: dict[str, bool], choices: dict[str, str]
) -> dict[str, object]:
    problems: dict[str, str] = {}
    ticked: list[str] = []
    picked: dict[str, str] = {}
    for f in doc.fields:
        if f.type == "check":
            if acknowledged.get(f.key):
                ticked.append(f.key)
            else:
                problems[f.key] = "Tick this to continue"
        elif f.type == "choice":
            if choices.get(f.key) in {v for v, _ in f.options}:
                picked[f.key] = choices[f.key]
            else:
                problems[f.key] = "Choose one"
        elif value := choices.get(f.key, "").strip():
            picked[f.key] = value[:120]
    if problems:
        raise ApiError(422, "ack_required", "Tick every box and make your choices.", problems)
    return {"acknowledged": ticked, "choices": picked}


async def sign(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    kind: ConsentKind,
    party_id: uuid.UUID | None,
    version: str,
    text_sha256: str,
    signed_name: str,
    acknowledged: dict[str, bool],
    choices: dict[str, str],
    ip: str | None,
    user_agent: str | None,
) -> ConsentRecord:
    doc = await render_for(session, user_id, kind, party_id, view=True)
    if version != doc.version or text_sha256 != doc.sha256:
        raise ApiError(409, "stale_document", "This document changed. Please read the new version.")
    if (done := await _signed(session, user_id, doc, party_id)) is not None:
        return done
    profile = await session.get(Profile, user_id)
    assert profile is not None
    if _norm(signed_name) != _norm(profile.full_name):
        raise ApiError(
            422, "name_mismatch", "Type your full name exactly as it is on your account.",
            {"signed_name": "Must match your account name"},
        )  # fmt: skip
    return await _store(
        session, user_id, doc, party_id, signed_name.strip(),
        _answers(doc, acknowledged, choices), ip, user_agent,
    )  # fmt: skip


async def _store(
    session: AsyncSession,
    user_id: uuid.UUID,
    doc: Rendered,
    party_id: uuid.UUID | None,
    signed_name: str,
    answers: dict[str, object],
    ip: str | None,
    user_agent: str | None,
) -> ConsentRecord:
    now = clock.utcnow()
    record = ConsentRecord(
        user_id=user_id, kind=doc.kind, version=doc.version, text_sha256=doc.sha256,
        text=doc.text, party_id=party_id, signed_name=signed_name, accepted_at=now, ip=ip,
        user_agent=(user_agent or "")[:300] or None, answers=answers,
    )  # fmt: skip
    try:
        async with session.begin_nested():  # a parallel double-tap loses to the unique index
            session.add(record)
    except IntegrityError:
        done = await _signed(session, user_id, doc, party_id)
        assert done is not None
        return done
    if doc.kind == ConsentKind.terms:
        user = await session.get(User, user_id)
        if user is not None and user.terms_accepted_at is None:
            user.terms_accepted_at = now
    elif doc.kind == ConsentKind.host_agreement:
        account = await session.get(HostAccount, user_id)
        # Only an existing host account: the row is created by onboarding, with a payout account.
        if account is not None and account.agreement_at is None:
            account.agreement_at = now
    await session.flush()
    return record


async def record_signup_terms(
    session: AsyncSession,
    user_id: uuid.UUID,
    full_name: str,
    ip: str | None,
    user_agent: str | None,
) -> None:
    """Signing up with the terms box ticked is a click-through: keep the same proof as any other."""
    doc = await render_for(session, user_id, ConsentKind.terms, None)
    answers: dict[str, object] = {"acknowledged": [f.key for f in doc.fields], "choices": {}}
    await _store(session, user_id, doc, None, full_name, answers, ip, user_agent)


# ---- reading ----


def to_out(record: ConsentRecord, party_title: str | None) -> dict[str, object]:
    return {
        "id": record.id, "kind": record.kind, "version": record.version,
        "title": DOCS[record.kind][1], "party_id": record.party_id, "party_title": party_title,
        "signed_name": record.signed_name, "accepted_at": record.accepted_at,
        "text": record.text, "sha256": record.text_sha256, "answers": record.answers,
    }  # fmt: skip


async def mine(session: AsyncSession, user_id: uuid.UUID) -> list[dict[str, object]]:
    rows = (
        await session.execute(
            select(ConsentRecord, Party.title)
            .outerjoin(Party, Party.id == ConsentRecord.party_id)
            .where(ConsentRecord.user_id == user_id)
            .order_by(ConsentRecord.accepted_at.desc(), ConsentRecord.id)
            .limit(200)
        )
    ).all()
    return [to_out(r, title) for r, title in rows]


async def party_title(session: AsyncSession, party_id: uuid.UUID | None) -> str | None:
    return (
        await session.scalar(select(Party.title).where(Party.id == party_id)) if party_id else None
    )


async def mine_one(
    session: AsyncSession, user_id: uuid.UUID, consent_id: uuid.UUID
) -> ConsentRecord:
    record = await session.get(ConsentRecord, consent_id)
    if record is None or record.user_id != user_id:
        raise ApiError(404, "not_found", "Agreement not found.")
    return record


def printable(record: ConsentRecord) -> str:
    """A self-contained page the person can print or save as PDF."""
    body = html.escape(record.text)
    facts = [
        ("Signed by", record.signed_name),
        ("Signed at (UTC)", record.accepted_at.strftime("%Y-%m-%d %H:%M:%S")),
        ("Version", record.version),
        ("Document fingerprint (SHA-256)", record.text_sha256),
        ("Reference", str(record.id)),
    ]
    rows = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>" for k, v in facts)
    return (
        "<!doctype html><html lang=en><meta charset=utf-8>"
        f"<title>{html.escape(DOCS[record.kind][1])}</title>"
        "<style>body{font:16px/1.5 Georgia,serif;max-width:42rem;margin:2rem auto;padding:0 1rem}"
        "th{text-align:left;padding-right:1rem;vertical-align:top}td{word-break:break-all}"
        "pre{white-space:pre-wrap;font:inherit}</style>"
        f"<table>{rows}</table><hr><pre>{body}</pre>"
    )


async def lookup(
    session: AsyncSession,
    user: str | None,
    party_id: uuid.UUID | None,
    booking_id: uuid.UUID | None,
) -> list[dict[str, object]]:
    """Admin: signed agreements by person (id, username or email), party, or booking."""
    if not (user or party_id or booking_id):
        raise ApiError(422, "validation_error", "Give a user, a party or a booking.")
    q = (
        select(ConsentRecord, Party.title, Profile.username)
        .join(Profile, Profile.user_id == ConsentRecord.user_id)
        .join(User, User.id == ConsentRecord.user_id)
        .outerjoin(Party, Party.id == ConsentRecord.party_id)
        .order_by(ConsentRecord.accepted_at.desc(), ConsentRecord.id)
        .limit(200)
    )
    if user:
        try:
            q = q.where(ConsentRecord.user_id == uuid.UUID(user))
        except ValueError:
            q = q.where(or_(Profile.username == user.lower(), User.email == user.lower()))
    if party_id:
        q = q.where(ConsentRecord.party_id == party_id)
    if booking_id:  # a waiver covers the party, so a booking means "this guest, this party"
        b = await session.get(Booking, booking_id)
        if b is None:
            raise ApiError(404, "not_found", "Booking not found.")
        q = q.where(ConsentRecord.user_id == b.guest_id, ConsentRecord.party_id == b.party_id)
    return [
        {**to_out(r, title), "user_id": r.user_id, "username": username, "ip": r.ip,
         "user_agent": r.user_agent}
        for r, title, username in (await session.execute(q)).all()
    ]  # fmt: skip
