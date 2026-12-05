"""Fill a DEV database with lots of rows, to see how the app behaves at size.

    ENVIRONMENT=dev python -m app.scripts.bulk_seed --users 5000 --parties 20000 --bookings 150000

Rows are inserted straight into the tables (not through the services), in batches, so 150,000
bookings take seconds. The people have no usable password and the photos are pretend file names.
Never run it against real data: it refuses unless ENVIRONMENT=dev.
"""

import argparse
import asyncio
import random
import uuid
from datetime import timedelta

from sqlalchemy import insert

from app.core import clock
from app.core.config import get_settings
from app.core.db import create_schema, transaction
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, PartyType, VenueType, VerificationStatus
from app.models.party import Party, PartyPhoto, PartyPrivate, TicketTier
from app.models.profile import Profile
from app.models.user import User
from app.services.vibes import VIBES

AREAS = [
    ("Hauz Khas, South Delhi", 28.5494, 77.2001), ("Saket, South Delhi", 28.5245, 77.2066),
    ("Sector 29, Gurugram", 28.4595, 77.0680), ("Sector 18, Noida", 28.5700, 77.3260),
    ("Indiranagar, Bengaluru", 12.9784, 77.6408), ("Bandra West, Mumbai", 19.0596, 72.8295),
]  # fmt: skip


def batches(rows: list[dict], size: int = 3000):  # type: ignore[type-arg]
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


async def main(users: int, parties: int, bookings: int) -> None:
    if get_settings().environment != "dev":
        raise SystemExit("bulk_seed only runs with ENVIRONMENT=dev.")
    await create_schema()
    rng = random.Random(7)
    now = clock.utcnow()
    hosts = max(10, users // 10)
    uid = [uuid.uuid4() for _ in range(users)]
    async with transaction() as s:
        for chunk in batches(
            [{"id": u, "email": f"bulk{i}@bulk.example", "password_hash": "x", "terms_accepted_at": now,
              "email_verified_at": now} for i, u in enumerate(uid)]
        ):  # fmt: skip
            await s.execute(insert(User), chunk)
        for chunk in batches(
            [{"user_id": u, "username": f"bulk_{i}", "full_name": f"Bulk Person{i} Surname{i}",
              "dob": now.date().replace(year=now.year - 25), "is_host": i < hosts,
              "verification_status": VerificationStatus.verified} for i, u in enumerate(uid)]
        ):  # fmt: skip
            await s.execute(insert(Profile), chunk)

        party_rows, private_rows, photo_rows, tier_rows = [], [], [], []
        pid = [uuid.uuid4() for _ in range(parties)]
        tiers_of: dict[uuid.UUID, list[uuid.UUID]] = {}
        for i, p in enumerate(pid):
            area, lat, lng = rng.choice(AREAS)
            start = now + timedelta(days=rng.randint(0, 90), hours=rng.randint(0, 23))
            party_rows.append({
                "id": p, "host_id": uid[rng.randrange(hosts)], "slug": f"bulk-party-{i}", "title": f"Bulk party {i}",
                "type": PartyType.house_party, "description": "x" * 120, "venue_type": VenueType.own_home,
                "vibe_tags": rng.sample(VIBES, rng.randint(1, 3)), "start_at": start,
                "end_at": start + timedelta(hours=4), "capacity": 30, "area_label": area,
                "lat": lat + rng.uniform(-0.05, 0.05), "lng": lng + rng.uniform(-0.05, 0.05),
                "status": PartyStatus.live, "published_at": now,
            })  # fmt: skip
            private_rows.append({"party_id": p, "full_address": "1 Bulk Lane"})
            for k in range(rng.randint(1, 3)):
                photo_rows.append({"party_id": p, "path": f"parties/{p}/{k}.webp", "position": k})
            ids = []
            for k in range(2):
                tid = uuid.uuid4()
                ids.append(tid)
                tier_rows.append({"id": tid, "party_id": p, "name": f"Tier {k}", "price_paise": rng.choice([0, 29900, 49900, 99900]), "quantity": 15, "position": k})  # fmt: skip
            tiers_of[p] = ids
        for model, rows in (
            (Party, party_rows),
            (PartyPrivate, private_rows),
            (PartyPhoto, photo_rows),
            (TicketTier, tier_rows),
        ):
            for chunk in batches(rows):
                await s.execute(insert(model), chunk)

        booking_rows = []
        for _ in range(bookings):
            p = pid[rng.randrange(parties)]
            booking_rows.append({
                "party_id": p, "tier_id": tiers_of[p][0], "guest_id": uid[rng.randrange(hosts, users)],
                "quantity": 1, "amount_paise": 49900, "fee_paise": 2500, "commission_bps": 500,
                "status": rng.choice([BookingStatus.confirmed, BookingStatus.confirmed, BookingStatus.cancelled_by_guest]),
            })  # fmt: skip
        seen: set[tuple] = set()  # type: ignore[type-arg]
        for r in booking_rows:  # a guest has one live booking per party: drop repeats
            key = (r["party_id"], r["guest_id"])
            if key in seen:
                r["status"] = BookingStatus.cancelled_by_guest
            seen.add(key)
        for chunk in batches(booking_rows):
            await s.execute(insert(Booking), chunk)
    print(f"inserted {users} people, {parties} parties, {len(booking_rows)} bookings")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=5000)
    ap.add_argument("--parties", type=int, default=20000)
    ap.add_argument("--bookings", type=int, default=150000)
    a = ap.parse_args()
    asyncio.run(main(a.users, a.parties, a.bookings))
