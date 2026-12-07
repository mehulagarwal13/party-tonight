import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core import clock
from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.schemas.host_extras import (
    AnnouncementIn,
    AnnouncementOut,
    Checklist,
    CoHostIn,
    Earnings,
    RepeatIn,
    StaffInvite,
    StaffMember,
    SuperhostOut,
)
from app.schemas.party import PartyOut
from app.services import announcements, cohosts, host_reports, parties, superhost
from app.services.verification import HostUser, VerifiedUser

router = APIRouter(tags=["host"])
_invites = RateLimiter(limit=20, window=3600)


# ---- repeating parties ----


@router.post("/host/parties/{party_id}/repeat", status_code=201)
async def repeat_party(
    party_id: uuid.UUID, body: RepeatIn, user: HostUser, session: DbSession
) -> list[PartyOut]:
    """Draft copies on the same weekday and time. Each is reviewed and submitted on its own."""
    return await parties.repeat(session, user.id, party_id, body.every, body.count)


# ---- co-hosts (door staff with an account) ----


@router.get("/host/parties/{party_id}/cohosts")
async def my_team(party_id: uuid.UUID, user: HostUser, session: DbSession) -> list[StaffMember]:
    return [StaffMember(**m) for m in await cohosts.team(session, user.id, party_id)]  # type: ignore[arg-type]


@router.post("/host/parties/{party_id}/cohosts", status_code=204)
async def invite_cohost(
    party_id: uuid.UUID, body: CoHostIn, user: HostUser, session: DbSession
) -> None:
    _invites.hit(str(user.id))
    await cohosts.invite(session, user.id, party_id, body.username)


@router.delete("/host/parties/{party_id}/cohosts/{username}", status_code=204)
async def remove_cohost(
    party_id: uuid.UUID, username: str, user: AuthUser, session: DbSession
) -> None:
    """The host removes someone, or a co-host leaves."""
    await cohosts.remove(session, user.id, party_id, username)


@router.get("/me/cohosting")
async def my_staff_parties(user: AuthUser, session: DbSession) -> list[StaffInvite]:
    return [
        StaffInvite(
            party_id=p.id, title=p.title, start_at=p.start_at, area_label=p.area_label,
            host_first_name=h.full_name.split()[0], accepted=at is not None,
        )
        for p, h, at in await cohosts.mine(session, user.id)
    ]  # fmt: skip


@router.post("/me/cohosting/{party_id}/accept", status_code=204)
async def accept_invite(party_id: uuid.UUID, user: VerifiedUser, session: DbSession) -> None:
    await cohosts.answer(session, user.id, party_id, True)


@router.post("/me/cohosting/{party_id}/decline", status_code=204)
async def decline_invite(party_id: uuid.UUID, user: AuthUser, session: DbSession) -> None:
    await cohosts.answer(session, user.id, party_id, False)


# ---- updates to everyone with a ticket ----


@router.post("/host/parties/{party_id}/announcements", status_code=201)
async def send_update(
    party_id: uuid.UUID, body: AnnouncementIn, user: HostUser, session: DbSession
) -> AnnouncementOut:
    return await announcements.post(session, user.id, party_id, body.text)


@router.get("/parties/{party_id}/announcements")
async def read_updates(
    party_id: uuid.UUID, user: AuthUser, session: DbSession
) -> list[AnnouncementOut]:
    return await announcements.for_party(session, user.id, party_id)


# ---- takeaways ----


def _download(name: str, body: str) -> Response:
    return Response(
        body, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )  # fmt: skip


@router.get("/host/parties/{party_id}/guests.csv")
async def guests_csv(party_id: uuid.UUID, user: VerifiedUser, session: DbSession) -> Response:
    name, body = await host_reports.guests_csv(session, user.id, party_id)
    return _download(name, body)


@router.get("/host/earnings")
async def my_earnings(
    user: HostUser, session: DbSession, fy: Annotated[int | None, Query(ge=2024, le=2100)] = None
) -> Earnings:
    """Finished parties of an Indian financial year (April to March) with what each paid."""
    return await host_reports.earnings(session, user.id, fy)


@router.get("/host/earnings.csv")
async def earnings_csv(
    user: HostUser, session: DbSession, fy: Annotated[int | None, Query(ge=2024, le=2100)] = None
) -> Response:
    e = await host_reports.earnings(session, user.id, fy)
    return _download(f"earnings-{e.fy_label}.csv", host_reports.earnings_csv(e))


@router.get("/host/superhost")
async def superhost_progress(user: AuthUser, session: DbSession) -> SuperhostOut:
    """How close this host is to Superhost (checked every hour), and what it brings."""
    return await superhost.progress(session, user.id, clock.utcnow())


@router.get("/host/checklist")
async def checklist(user: AuthUser, session: DbSession) -> Checklist:
    return await host_reports.checklist(session, user.id)
