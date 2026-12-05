import asyncio
import io
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import get_storage
from app.core.errors import ApiError
from app.core.timewin import IST
from app.models.enums import PartyStatus
from app.models.party import Party, PartyPhoto, TicketTier

WIDTH, HEIGHT = 1080, 1920  # Instagram story size
ACCENT = (167, 139, 250)  # the app's accent
ACCENT_END = (240, 171, 252)  # where the accent gradient ends (soft lilac-pink)


@dataclass(frozen=True)
class Look:
    bg: tuple[int, int, int]
    ink: tuple[int, int, int]
    muted: tuple[int, int, int]
    sticker: str | None  # a tilted label, or none


StoryStyle = Literal["classic", "violet", "night"]
STYLES: dict[str, Look] = {
    "classic": Look((244, 238, 227), (17, 17, 17), (94, 87, 76), None),  # the app's beige and black
    "violet": Look(ACCENT, (17, 17, 17), (45, 27, 95), "SEE YOU THERE"),
    "night": Look((14, 14, 13), (241, 234, 223), (168, 160, 149), "I'M GOING"),
}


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


def _stick(img: Image.Image, look: Look) -> None:
    """A tilted sticker on the photo corner (its own layer, rotated, then pasted)."""
    font = ImageFont.load_default(size=64)
    label = look.sticker or ""
    layer = Image.new("RGBA", (760, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pill = ACCENT if look.bg != ACCENT else look.ink
    d.rounded_rectangle((10, 20, 750, 180), radius=80, fill=pill)
    on = (17, 17, 17) if pill == ACCENT else ACCENT  # always dark on the accent, accent on dark
    width = d.textlength(label, font=font)
    d.text(((760 - width) / 2, 62), label, font=font, fill=on)
    layer = layer.rotate(8, expand=True, resample=Image.Resampling.BICUBIC)
    img.paste(layer, (WIDTH - layer.width - 40, 70), layer)


def _draw(text: StoryText, cover: bytes | None, style: str = "classic") -> bytes:
    look = STYLES[style]
    if look.bg == ACCENT:  # the accent look is a gradient, like everywhere else in the app
        ramp = Image.linear_gradient("L").resize(
            (WIDTH, HEIGHT)
        )  # black at the top, white at the bottom
        img = Image.composite(
            Image.new("RGB", (WIDTH, HEIGHT), ACCENT_END),
            Image.new("RGB", (WIDTH, HEIGHT), ACCENT),
            ramp,
        )
    else:
        img = Image.new("RGB", (WIDTH, HEIGHT), look.bg)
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
        draw.text((70, y), line, font=title_font, fill=look.ink)
        y += 108
    y += 24
    for line in (text.when, text.area):
        if line:
            draw.text((70, y), line, font=body_font, fill=look.muted)
            y += 74
    draw.text((70, y + 20), text.seats, font=body_font, fill=look.ink)
    draw.text((70, HEIGHT - 110), "PROJECT PARTY", font=small_font, fill=look.muted)
    if look.sticker:
        _stick(img, look)
    out = io.BytesIO()
    img.save(out, "PNG")  # a fresh image: no metadata is carried over from the cover photo
    return out.getvalue()


async def render_story(session: AsyncSession, slug: str, style: StoryStyle = "classic") -> bytes:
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
    return await asyncio.to_thread(_draw, text, cover, style)
