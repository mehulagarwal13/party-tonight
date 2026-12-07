from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.core.db import DbSession
from app.core.security import AuthUser
from app.models.profile import Profile
from app.services import whatsapp

router = APIRouter(tags=["me"])


class SwitchIn(BaseModel):
    enabled: bool


@router.put("/me/whatsapp", status_code=204)
async def whatsapp_alerts(body: SwitchIn, user: AuthUser, session: DbSession) -> Response:
    """Ticket, "starts soon" and waitlist-seat messages on WhatsApp (needs a confirmed phone)."""
    await whatsapp.set_alerts(session, user.id, body.enabled)
    return Response(status_code=204)


@router.put("/me/share-going", status_code=204)
async def share_going(body: SwitchIn, user: AuthUser, session: DbSession) -> Response:
    """Whether friends (people who follow each other) see which parties I am going to."""
    profile = await session.get(Profile, user.id)
    if profile is not None:
        profile.share_going = body.enabled
    return Response(status_code=204)
