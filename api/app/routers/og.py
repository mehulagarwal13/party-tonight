"""Link previews. WhatsApp, Instagram, Telegram and Slack show a picture and a title when a party
link is shared, but they read only the raw page and do not run the web app. nginx sends those
crawlers here (see deploy/nginx.conf.example); everyone else gets the normal app. Only what is
already public about a party appears: never the address or anyone's contact details."""

import html
import json

from fastapi import APIRouter, Response

from app.core.config import get_settings
from app.core.db import DbSession
from app.core.timewin import IST
from app.services import discover

router = APIRouter(tags=["share"])


def _money(paise: int) -> str:
    rupees = paise / 100
    return (
        "Free" if paise == 0 else f"₹{rupees:,.0f}" if rupees == int(rupees) else f"₹{rupees:,.2f}"
    )


@router.get("/og/p/{slug}", response_class=Response)
async def party_preview(slug: str, session: DbSession) -> Response:
    party = await discover.party_public(session, slug)  # 404 for anything not public
    base = get_settings().web_base_url.rstrip("/")
    url = f"{base}/p/{party.slug}"
    prices = [t.price_paise for t in party.tiers if t.on_sale]
    when = party.start_at.astimezone(IST).strftime("%a %-d %b, %-I:%M %p")
    bits = [when, party.area_label or "", f"from {_money(min(prices))}" if prices else ""]
    description = " · ".join(b for b in bits if b)
    image = f"{base}{party.photos[0]}" if party.photos else f"{base}/icons/icon-512.png"
    e = html.escape
    area = party.area_label or ""
    event = {  # only what is public: the AREA, never the address
        "@context": "https://schema.org",
        "@type": "Event",
        "name": party.title,
        "description": description,
        "startDate": party.start_at.isoformat(),
        "endDate": party.end_at.isoformat(),
        "image": [image],
        "url": url,
        "eventStatus": "https://schema.org/EventCancelled"
        if party.status == "cancelled"
        else "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "location": {
            "@type": "Place",
            "name": area or "India",
            "address": {"@type": "PostalAddress", "addressLocality": area, "addressCountry": "IN"},
        },
        "organizer": {"@type": "Person", "name": party.host.first_name},
    }
    if prices:
        event["offers"] = {
            "@type": "Offer", "price": f"{min(prices) / 100:.2f}", "priceCurrency": "INR",
            "url": url, "availability": "https://schema.org/InStock"
            if not party.sold_out else "https://schema.org/SoldOut",
        }  # fmt: skip
    # Inside a <script> block nothing may look like markup: escape the three characters that could.
    ld = (
        json.dumps(event, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{e(party.title)} · Project Party</title>"
        f'<meta name="description" content="{e(description)}">'
        '<meta property="og:type" content="website">'
        '<meta property="og:site_name" content="Project Party">'
        f'<meta property="og:title" content="{e(party.title)}">'
        f'<meta property="og:description" content="{e(description)}">'
        f'<meta property="og:image" content="{e(image)}">'
        f'<meta property="og:url" content="{e(url)}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{e(party.title)}">'
        f'<meta name="twitter:image" content="{e(image)}">'
        f'<meta http-equiv="refresh" content="0;url={e(url)}">'
        f'<script type="application/ld+json">{ld}</script>'
        f'</head><body><a href="{e(url)}">{e(party.title)}</a></body></html>'
    )
    return Response(
        page,
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300"},
    )
