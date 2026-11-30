"""What search engines read: a list of every public party, and what they may crawl. nginx serves
/sitemap.xml and /robots.txt from here (see deploy/nginx.conf.example)."""

import html
from datetime import datetime

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.core import clock
from app.core.config import get_settings
from app.core.db import DbSession
from app.models.enums import ProfileStatus
from app.models.party import Party
from app.models.profile import Profile
from app.services.discover import PUBLIC_STATUSES

router = APIRouter(prefix="/seo", tags=["seo"])
STATIC = ("/", "/about", "/help", "/terms", "/privacy", "/community", "/refunds", "/host-agreement")
MAX_URLS = 5000  # the sitemap format allows 50,000; we are nowhere near that


@router.get("/sitemap.xml", response_class=Response)
async def sitemap(session: DbSession) -> Response:
    base = get_settings().web_base_url.rstrip("/")
    rows = (
        await session.execute(
            select(Party.slug, Party.updated_at)
            .join(Profile, Profile.user_id == Party.host_id)
            .where(
                Party.status.in_(PUBLIC_STATUSES),
                Party.slug.is_not(None),
                Profile.status == ProfileStatus.active,
                Party.end_at > clock.utcnow(),  # only parties still to come are worth finding
            )
            .order_by(Party.updated_at.desc())
            .limit(MAX_URLS)
        )
    ).all()

    def url(path: str, last: datetime | None = None) -> str:
        mod = f"<lastmod>{last.date().isoformat()}</lastmod>" if last else ""
        return f"<url><loc>{html.escape(base + path)}</loc>{mod}</url>"

    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(url(p) for p in STATIC)
        + "".join(url(f"/p/{slug}", at) for slug, at in rows)
        + "</urlset>"
    )
    return Response(
        body, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get("/robots.txt", response_class=Response)
async def robots() -> Response:
    base = get_settings().web_base_url.rstrip("/")
    text = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        "Disallow: /admin\n"
        "Disallow: /host\n"
        "Disallow: /me\n"
        "Disallow: /tickets\n"
        "Disallow: /messages\n"
        "Disallow: /door/\n"
        "Disallow: /verify\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return Response(
        text, media_type="text/plain", headers={"Cache-Control": "public, max-age=3600"}
    )
