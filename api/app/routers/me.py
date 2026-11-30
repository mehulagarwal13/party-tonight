import json

from fastapi import APIRouter, Response, UploadFile

from app.core.db import DbSession
from app.core.ratelimit import RateLimiter
from app.core.security import AuthUser
from app.schemas.profile import DeleteAccountIn, MeOut, ProfilePatch, PublicProfileOut
from app.services import data_export, profiles
from app.services.audit import write_audit
from app.services.images import MAX_UPLOAD_BYTES

router = APIRouter(tags=["profile"])
_exports = RateLimiter(limit=5, window=86400)
_delete_tries = RateLimiter(limit=5, window=3600)  # a stolen token must not guess passwords here


@router.get("/me")
async def get_me(user: AuthUser, session: DbSession) -> MeOut:
    return await profiles.get_me(session, user.id)


@router.patch("/me")
async def update_me(patch: ProfilePatch, user: AuthUser, session: DbSession) -> MeOut:
    return await profiles.update_me(session, user.id, patch)


@router.put("/me/photo")
async def upload_photo(file: UploadFile, user: AuthUser, session: DbSession) -> MeOut:
    data = await file.read(MAX_UPLOAD_BYTES + 1)  # never read more than the limit plus one byte
    return await profiles.set_photo(session, user.id, data)


@router.get("/me/export")
async def export_my_data(user: AuthUser, session: DbSession) -> Response:
    """Everything we hold about me, as a JSON file to keep (a few times a day at most)."""
    _exports.hit(str(user.id))
    data = await data_export.export(session, user.id)
    await write_audit(session, user.id, "data.export", "user", user.id, {})
    return Response(
        json.dumps(data, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="project-party-my-data.json"'},
    )


@router.post("/me/delete", status_code=204)
async def delete_me(body: DeleteAccountIn, user: AuthUser, session: DbSession) -> None:
    """Erase my account. Needs my password; refused while a booking, party or payout is open."""
    _delete_tries.hit(str(user.id))
    await profiles.delete_account(session, user.id, body.password)


@router.get("/u/{username}")
async def public_profile(username: str, session: DbSession) -> PublicProfileOut:
    return await profiles.public_profile(session, username)
