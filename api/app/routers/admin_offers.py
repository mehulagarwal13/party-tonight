import uuid

from fastapi import APIRouter, Depends

from app.core import clock
from app.core.db import DbSession
from app.core.security import AuthUser, require_role
from app.models.enums import Role
from app.models.offer import OfferStatus
from app.schemas.offer import AdminOffer, OfferBody, OfferPatch, PreviewIn, PreviewOut
from app.services import offers
from app.services.audit import write_audit

router = APIRouter(
    prefix="/admin/offers", tags=["admin"], dependencies=[Depends(require_role(Role.admin))]
)


async def _one(session: DbSession, offer_id: uuid.UUID) -> AdminOffer:
    return (await offers.list_with_stats(session, clock.utcnow(), offer_id))[0]


@router.get("")
async def list_offers(session: DbSession) -> list[AdminOffer]:
    return await offers.list_with_stats(session, clock.utcnow())


@router.post("/preview")
async def preview(body: PreviewIn) -> PreviewOut:
    """What a guest would save on a sample booking. Changes nothing."""
    return offers.preview(
        body.kind, body.value, body.max_discount_paise, body.min_ticket_paise, body.ticket_paise
    )


@router.post("", status_code=201)
async def create_offer(body: OfferBody, admin: AuthUser, session: DbSession) -> AdminOffer:
    row = await offers.create(session, admin.id, body, clock.utcnow())
    await write_audit(
        session, admin.id, "offer.create", "offer", row.id,
        {"title": row.title, "kind": row.kind.value, "value": row.value,
         "budget": row.budget_paise},
    )  # fmt: skip
    return await _one(session, row.id)


@router.patch("/{offer_id}")
async def edit_offer(
    offer_id: uuid.UUID, body: OfferPatch, admin: AuthUser, session: DbSession
) -> AdminOffer:
    row = await offers.update_offer(session, offer_id, body, clock.utcnow())
    await write_audit(
        session, admin.id, "offer.update", "offer", row.id,
        body.model_dump(exclude_unset=True, mode="json"),
    )  # fmt: skip
    return await _one(session, row.id)


async def _switch(
    offer_id: uuid.UUID, new: OfferStatus, action: str, admin: AuthUser, session: DbSession
) -> AdminOffer:
    row = await offers.set_status(session, offer_id, new)
    await write_audit(session, admin.id, action, "offer", row.id, {"title": row.title})
    return await _one(session, row.id)


@router.post("/{offer_id}/pause")
async def pause_offer(offer_id: uuid.UUID, admin: AuthUser, session: DbSession) -> AdminOffer:
    return await _switch(offer_id, OfferStatus.paused, "offer.pause", admin, session)


@router.post("/{offer_id}/resume")
async def resume_offer(offer_id: uuid.UUID, admin: AuthUser, session: DbSession) -> AdminOffer:
    return await _switch(offer_id, OfferStatus.active, "offer.resume", admin, session)


@router.post("/{offer_id}/end")
async def end_offer(offer_id: uuid.UUID, admin: AuthUser, session: DbSession) -> AdminOffer:
    return await _switch(offer_id, OfferStatus.ended, "offer.end", admin, session)
