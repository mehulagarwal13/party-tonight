import base64
import json
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import and_, func, or_, select, update

from app.core import clock
from app.core.db import DbSession
from app.core.errors import ApiError
from app.core.security import AuthUser
from app.models.notification import Notification
from app.schemas.notifications import NotificationOut, NotificationPage, ReadIn

router = APIRouter(prefix="/me/notifications", tags=["notifications"])


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        when, nid = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        parsed = datetime.fromisoformat(when)
        if parsed.tzinfo is None:
            raise ValueError("naive time")
        return parsed, uuid.UUID(nid)
    except (ValueError, TypeError) as exc:
        raise ApiError(422, "invalid_cursor", "That page link is not valid.") from exc


@router.get("")
async def list_notifications(
    user: AuthUser,
    session: DbSession,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> NotificationPage:
    q = select(Notification).where(Notification.user_id == user.id)
    if cursor:  # newest first, so "after" the cursor means older
        at, nid = _decode(cursor)
        q = q.where(
            or_(
                Notification.created_at < at,
                and_(Notification.created_at == at, Notification.id < nid),
            )
        )
    rows = (
        await session.scalars(
            q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1)
        )
    ).all()
    more = len(rows) > limit
    rows = rows[:limit]
    unread = (
        await session.execute(
            select(func.count()).where(
                Notification.user_id == user.id, Notification.read_at.is_(None)
            )
        )
    ).scalar_one()
    nxt = None
    if more and rows:
        raw = json.dumps([rows[-1].created_at.isoformat(), str(rows[-1].id)]).encode()
        nxt = base64.urlsafe_b64encode(raw).decode()
    return NotificationPage(
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                body=n.body,
                data=n.data,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in rows
        ],
        unread=int(unread),
        next_cursor=nxt,
    )


@router.post("/read", status_code=204)
async def mark_read(body: ReadIn, user: AuthUser, session: DbSession) -> None:
    """Mark the given notifications (or all) read. Other people's ids are ignored."""
    q = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if body.ids is not None:
        q = q.where(Notification.id.in_(body.ids))
    await session.execute(q.values(read_at=clock.utcnow()))
