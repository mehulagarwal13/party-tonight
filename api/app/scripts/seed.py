"""Fill the dev database with hosts and live parties so the feed has something to show.

    python -m app.scripts.seed        (safe to run twice: it skips if already seeded)

Hosts sign in with host1@seed.example ... host8@seed.example, password "password123".
Photos are generated gradients, never stock images.
"""

import asyncio
import io
import random
import secrets
import uuid
from datetime import date, datetime, timedelta

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from sqlalchemy import select

from app.adapters.storage import get_storage
from app.core import clock
from app.core.config import get_settings
from app.core.db import create_schema, transaction
from app.core.security import hash_password
from app.core.timewin import IST, window
from app.models.enums import (
    AlcoholPolicy,
    BookingMode,
    CancellationPolicy,
    FoodOption,
    PartyStatus,
    PartyType,
    Role,
    VenueType,
    VerificationStatus,
)
from app.models.host_account import HostAccount
from app.models.party import Party, PartyPhoto, PartyPrivate, TicketTier
from app.models.profile import Profile
from app.models.user import User
from app.services.images import clean_image
from app.services.parties import slugify
from app.services.vibes import VIBES

HOSTS = [
    ("Aarav Sharma", "aarav"),
    ("Meera Iyer", "meera"),
    ("Kabir Khanna", "kabir"),
    ("Zoya Ali", "zoya"),
    ("Rohan Gupta", "rohan"),
    ("Ishita Rao", "ishita"),
    ("Vikram Singh", "vikram"),
    ("Tara Nair", "tara"),
]
AREAS = {  # area -> a point inside it (so "near me" works on the demo data)
    "Hauz Khas, South Delhi": (28.5494, 77.2001),
    "Saket, South Delhi": (28.5245, 77.2066),
    "Vasant Kunj, South Delhi": (28.5200, 77.1590),
    "Defence Colony, South Delhi": (28.5730, 77.2330),
    "North Campus, North Delhi": (28.6900, 77.2100),
    "Sector 29, Gurugram": (28.4595, 77.0680),
    "Sector 18, Noida": (28.5700, 77.3260),
    "Indirapuram, Ghaziabad": (28.6420, 77.3690),
    "Lajpat Nagar, South Delhi": (28.5677, 77.2433),
    "Greater Kailash, South Delhi": (28.5486, 77.2380),
}
TITLES = [
    "Lo-fi & Board Games Night",
    "Rooftop Sunset Sessions",
    "Bollywood Throwback Dinner",
    "Indie Jam in the Terrace",
    "Karaoke Chaos",
    "Techno in the Basement",
    "Cosy Supper Club",
    "Retro Games & Pizza",
    "Open Mic & Chai",
    "Dance Floor in a Living Room",
    "Vinyl Listening Party",
    "Anime & Ramen Night",
    "Salsa for Beginners",
    "Quiz Night Deluxe",
    "Acoustic Evenings",
    "Terrace Barbecue",
    "Silent Disco Social",
    "Poetry & Poha",
    "Console Wars Tournament",
    "Garden Brunch Party",
    "New in Delhi Mixer",
    "90s Hits Night",
    "Cards & Cocktails (mocktails!)",
    "Sufi Evening",
    "Movie Under the Stars",
    "Jazz & Jalebi",
    "Potluck Dinner Club",
    "Dancehall Warm-up",
    "Sunday Slow Jam",
    "Pottery & Pals",
]
RULES = [
    "No smoking indoors",
    "No plus-ones",
    "Quiet after 10 PM",
    "Shoes off at the door",
    "Respect everyone",
]
PRICES = [0, 299, 399, 499, 699, 899, 1199]


_PALETTES = [  # warm evening light: [background top, background bottom, bokeh colours...]
    ((38, 22, 30), (120, 52, 60), [(255, 190, 120), (255, 120, 90), (250, 220, 170)]),
    ((14, 18, 36), (60, 50, 110), [(255, 200, 140), (170, 140, 255), (255, 150, 170)]),
    ((24, 30, 24), (70, 90, 60), [(255, 230, 160), (190, 230, 170), (255, 190, 110)]),
    ((40, 28, 20), (150, 90, 50), [(255, 215, 150), (255, 160, 100), (255, 240, 200)]),
    ((22, 24, 38), (46, 90, 120), [(180, 230, 255), (255, 210, 160), (255, 170, 190)]),
]


def fake_photo(rng: random.Random, size: tuple[int, int] = (900, 600)) -> bytes:
    """A soft, blurred 'party lights' picture: a dusk gradient with glowing bokeh circles."""
    top, bottom, glows = rng.choice(_PALETTES)
    img = Image.composite(
        Image.new("RGB", size, bottom),
        Image.new("RGB", size, top),
        Image.linear_gradient("L").resize(size),
    )
    glow = Image.new("RGB", size, (0, 0, 0))
    draw = ImageDraw.Draw(glow)
    for _ in range(rng.randint(14, 24)):
        x, y = rng.randint(0, size[0]), rng.randint(int(size[1] * 0.1), size[1])
        r = rng.randint(size[0] // 24, size[0] // 8)
        c = rng.choice(glows)
        k = rng.uniform(0.35, 0.95)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v * k) for v in c))
    glow = glow.filter(ImageFilter.GaussianBlur(size[0] // 60))
    out = io.BytesIO()
    ImageChops.screen(img, glow).save(out, "PNG")
    return out.getvalue()


def _start_times(rng: random.Random, n: int, now: datetime) -> list[datetime]:
    """A few parties tonight, the rest spread over three weeks.

    "Tonight" is whatever the feed's Tonight tab shows right now (it ends at 6 AM India time), so
    the three seeded parties land inside that window even when the seed runs after midnight.
    """
    local = now.astimezone(IST)
    _, window_end = window("tonight", now)
    first = local.replace(hour=20, minute=0, second=0, microsecond=0)
    if first < local + timedelta(minutes=30):
        first = local + timedelta(hours=1)
    first = min(
        first, window_end.astimezone(IST) - timedelta(minutes=45)
    )  # keep it inside the window
    first = max(first, local + timedelta(minutes=5))
    times = [first, first + timedelta(minutes=10), first + timedelta(minutes=20)]
    while len(times) < n:
        day = local + timedelta(days=rng.randint(1, 21))
        hour, minute = rng.choice([17, 18, 19, 20, 21]), rng.choice([0, 30])
        times.append(day.replace(hour=hour, minute=minute, second=0, microsecond=0))
    return [t.astimezone(clock.utcnow().tzinfo) for t in times[:n]]


async def seed(parties: int = 30, photos: tuple[int, int] = (2, 3), rng_seed: int = 42) -> int:
    if get_settings().environment != "dev":  # it creates accounts with a known password
        raise SystemExit("The seed script only runs with ENVIRONMENT=dev.")
    await create_schema()
    rng = random.Random(rng_seed)
    now = clock.utcnow()
    storage = get_storage()
    password_hash = await hash_password("password123")

    async with transaction() as session:
        if (await session.scalars(select(User).where(User.email == "host1@seed.example"))).first():
            return 0
        # A demo admin so the review screens can be tried (dev data only: seed refuses elsewhere).
        admin = User(
            email="admin@example.com", password_hash=password_hash, role=Role.admin,
            email_verified_at=now,
        )  # fmt: skip
        session.add(admin)
        await session.flush()
        session.add(
            Profile(
                user_id=admin.id, username="admin_demo", full_name="Demo Admin",
                dob=date(1990, 1, 1), verification_status=VerificationStatus.verified,
            )
        )  # fmt: skip
        host_ids: list[uuid.UUID] = []
        for i, (name, username) in enumerate(HOSTS, start=1):
            user = User(
                email=f"host{i}@seed.example",
                password_hash=password_hash,
                phone=f"+9190000000{i:02d}",
                phone_verified_at=now,
                email_verified_at=now,
            )
            session.add(user)
            await session.flush()
            session.add(
                HostAccount(user_id=user.id, payout_handle=f"host{i}@demobank", agreement_at=now)
            )
            avatar = await clean_image(fake_photo(rng, (400, 400)), max_side=512)
            await storage.save(f"avatars/{user.id.hex}-seed.webp", avatar)
            session.add(
                Profile(
                    user_id=user.id,
                    username=username,
                    full_name=name,
                    dob=date(1990 + i % 8, 3, 14),
                    photo_path=f"avatars/{user.id.hex}-seed.webp",
                    is_host=True,
                    verification_status=VerificationStatus.verified,
                    bio="Throwing small parties for new friends.",
                    interests=["music", "board games"],
                    city="Delhi",
                    rating_avg=round(rng.uniform(4.2, 5.0), 1),
                    rating_count=rng.randint(3, 40),
                )
            )
            host_ids.append(user.id)

        for title, start in zip(TITLES, _start_times(rng, parties, now), strict=False):
            alcohol = rng.choice(
                [AlcoholPolicy.none, AlcoholPolicy.byob, AlcoholPolicy.licensed_venue]
            )
            party = Party(
                host_id=rng.choice(host_ids),
                title=title,
                type=rng.choice(list(PartyType)),
                description=(
                    f"{title}: a small, friendly gathering. Expect good music, good company "
                    "and a relaxed pace. Come on your own, leave with new friends."
                ),
                vibe_tags=rng.sample(VIBES, rng.randint(1, 3)),
                venue_type=rng.choice(list(VenueType)),
                start_at=start,
                end_at=start + timedelta(hours=rng.randint(3, 5)),
                capacity=rng.choice([10, 12, 15, 20, 25, 30, 40, 60]),
                min_age={AlcoholPolicy.none: 18, AlcoholPolicy.byob: 21}.get(alcohol, 25),
                alcohol_policy=alcohol,
                food=rng.choice(list(FoodOption)),
                rules=rng.sample(RULES, 3),
                booking_mode=rng.choice([BookingMode.instant] * 3 + [BookingMode.request]),
                cancellation_policy=rng.choice(list(CancellationPolicy)),
                status=PartyStatus.live,
                area_label=(area := rng.choice(list(AREAS))),
                lat=AREAS[area][0] + rng.uniform(-0.004, 0.004),
                lng=AREAS[area][1] + rng.uniform(-0.004, 0.004),
                published_at=now,
            )
            party.slug = f"{slugify(title)}-{secrets.token_hex(2)}"
            session.add(party)
            await session.flush()
            session.add(
                PartyPrivate(
                    party_id=party.id, full_address="Seed address (not real)", address_notes=""
                )
            )

            seats = party.capacity or 10
            first = rng.choice([1, 1, 2])
            price = rng.choice(PRICES)
            split = [seats] if first == 1 else [seats // 3, seats - seats // 3]
            names = ["Regular"] if first == 1 else ["Early bird", "Regular"]
            sold_share = rng.choice([0, 0.2, 0.5, 0.8, 1.0])
            for pos, (tier_name, qty) in enumerate(zip(names, split, strict=True)):
                session.add(
                    TicketTier(
                        party_id=party.id,
                        name=tier_name,
                        quantity=qty,
                        position=pos,
                        price_paise=max(0, price - 100 * (len(names) - 1 - pos)) * 100
                        if price
                        else 0,
                        sold=int(qty * sold_share),
                    )
                )
            for pos in range(rng.randint(*photos)):
                key = f"parties/{party.id}/{uuid.uuid4().hex}.webp"
                await storage.save(key, await clean_image(fake_photo(rng), max_side=1600))
                session.add(PartyPhoto(party_id=party.id, path=key, position=pos))
        return parties


if __name__ == "__main__":
    created = asyncio.run(seed())
    print(f"seeded {created} parties" if created else "already seeded")
