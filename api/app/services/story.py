import asyncio
import io
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core.errors import ApiError
from app.core.timewin import IST
from app.models.enums import PartyStatus
from app.models.party import Party, PartyPhoto, TicketTier

WIDTH, HEIGHT = 1080, 1920  # Instagram story size
BG, INK, MUTED = (244, 238, 227), (17, 17, 17), (94, 87, 76)  # the app's beige and black


@dataclass(frozen=True)
class StoryText:
    """The only facts the card may show. No address, notes or host contact can be in here."""

    title: str
    when: str
    area: str
    seats: str


def seats_text(left: int) -> str:
    if left <= 0:
        return "Sold out"
    return f"Only {left} seat{'s' if left != 1 else ''} left" if left <= 5 else f"{left} seats left"


def when_text(start: datetime) -> str:
    local = start.astimezone(IST)
    return f"{local.strftime('%a %d %b')} · {local.strftime('%I:%M %p').lstrip('0')}"


def story_text(title: str, start: datetime, area: str | None, seats_left: int) -> StoryText:
    return StoryText(
        title=title, when=when_text(start), area=area or "", seats=seats_text(seats_left)
    )


def _wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return [*lines, line] if line else lines


def _draw(text: StoryText, cover: bytes | None) -> bytes:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    photo_h = 1100
    if cover:
        photo = Image.open(io.BytesIO(cover)).convert("RGB")
        scale = max(WIDTH / photo.width, photo_h / photo.height)  # fill the box, then crop
        photo = photo.resize((int(photo.width * scale) + 1, int(photo.height * scale) + 1))
        left, top = (photo.width - WIDTH) // 2, (photo.height - photo_h) // 2
        img.paste(photo.crop((left, top, left + WIDTH, top + photo_h)), (0, 0))
    draw = ImageDraw.Draw(img)
    title_font = ImageFont.load_default(size=88)
    body_font = ImageFont.load_default(size=52)
    small_font = ImageFont.load_default(size=40)
    y = photo_h + 70  # all text sits below the photo, never on top of it
    for line in _wrap(draw, text.title, title_font, WIDTH - 140)[:3]:
        draw.text((70, y), line, font=title_font, fill=INK)
        y += 108
    y += 24
    for line in (text.when, text.area):
        if line:
            draw.text((70, y), line, font=body_font, fill=MUTED)
            y += 74
    draw.text((70, y + 20), text.seats, font=body_font, fill=INK)
    draw.text((70, HEIGHT - 110), "PROJECT PARTY", font=small_font, fill=MUTED)
    out = io.BytesIO()
    img.save(out, "PNG")  # a fresh image: no metadata is carried over from the cover photo
    return out.getvalue()


async def render_story(session: AsyncSession, slug: str) -> bytes:
    party = (await session.scalars(select(Party).where(Party.slug == slug))).one_or_none()
    if party is None or party.status != PartyStatus.live or party.start_at is None:
        raise ApiError(404, "not_found", "Party not found.")
    left = sum(
        max(0, t.quantity - t.sold - t.held)
        for t in (
            await session.scalars(select(TicketTier).where(TicketTier.party_id == party.id))
        ).all()
    )
    first = (
        await session.scalars(
            select(PartyPhoto)
            .where(PartyPhoto.party_id == party.id)
            .order_by(PartyPhoto.position)
            .limit(1)
        )
    ).first()
    cover: bytes | None = None
    if first is not None:
        try:
            cover = await get_storage().read(first.path)
        except OSError:
            cover = None  # a missing file must not break sharing
    text = story_text(party.title, party.start_at, party.area_label, left)
    return await asyncio.to_thread(_draw, text, cover)
