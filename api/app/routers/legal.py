import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.models.consent import ConsentKind
from app.schemas.consent import ConsentOut, DocumentOut, FieldOut, SectionOut, SignIn
from app.services import consent
from app.services.legal_docs import Rendered

router = APIRouter(tags=["legal"])
_sign_tries = RateLimiter(limit=60, window=3600)


def _document_out(doc: Rendered, party_id: uuid.UUID | None, signed: bool) -> DocumentOut:
    return DocumentOut(
        kind=doc.kind, version=doc.version, title=doc.title, party_id=party_id,
        sections=[SectionOut(heading=h, body=p) for h, p in doc.sections],
        fields=[
            FieldOut(
                key=f.key, label=f.label, type=f.type,
                options=[{"value": v, "label": label} for v, label in f.options],
            )
            for f in doc.fields
        ],
        text=doc.text, sha256=doc.sha256, signed=signed,
    )  # fmt: skip


@router.get("/legal/documents/{kind}")
async def get_document(
    kind: ConsentKind,
    user: AuthUser,
    session: DbSession,
    party_id: uuid.UUID | None = Query(default=None),
) -> DocumentOut:
    """The text as it stands now, its version and hash. The signer sends the hash back."""
    doc, signed = await consent.document(session, user.id, kind, party_id)
    return _document_out(doc, party_id, signed)


@router.post("/consents", status_code=201)
async def sign(body: SignIn, request: Request, user: AuthUser, session: DbSession) -> ConsentOut:
    _sign_tries.hit(str(user.id))
    record = await consent.sign(
        session, user.id, kind=body.kind, party_id=body.party_id, version=body.version,
        text_sha256=body.text_sha256, signed_name=body.signed_name,
        acknowledged=body.acknowledged, choices=body.choices,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )  # fmt: skip
    title = await consent.party_title(session, record.party_id)
    return ConsentOut(**consent.to_out(record, title))  # type: ignore[arg-type]


@router.get("/me/consents")
async def my_consents(user: AuthUser, session: DbSession) -> list[ConsentOut]:
    """Everything I signed, newest first, with the exact words."""
    return [ConsentOut(**row) for row in await consent.mine(session, user.id)]  # type: ignore[arg-type]


@router.get("/me/consents/{consent_id}/document", response_class=HTMLResponse)
async def my_consent_page(
    consent_id: uuid.UUID, user: AuthUser, session: DbSession
) -> HTMLResponse:
    """A printable page (save as PDF from the browser) of one signed agreement."""
    record = await consent.mine_one(session, user.id, consent_id)
    return HTMLResponse(consent.printable(record))
