"""Gives the THROWAWAY app database some history so the points screens are not empty: six finished parties,
check-ins for the demo guest on four weeks in a row (a streak, a finished quest) and for several seed hosts
(a leaderboard with people on it). Runs the real points award job afterwards, so every point comes from the
real rules. Run with the API's python and the same env as the API (start-app.sh does this):
   DATABASE_URL=... ENVIRONMENT=dev UPLOADS_DIR=... api/.venv/bin/python tools/seed-points.py
"""

import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core import clock
from app.core.db import transaction
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus
from app.models.party import Party, TicketTier
from app.models.user import User
from app.workers import points as points_job

# days ago the six finished parties ended: one per week for four weeks, two of them this month
DAYS_AGO = [3, 5, 12, 19, 26, 33]
# who went to which party (index into DAYS_AGO); "guest" is guest@seed.example
ATTENDEES = {
    "guest@seed.example": [0, 1, 2, 3, 4],
    "host3@seed.example": [0, 1, 2, 3, 4, 5],
    "host4@seed.example": [0, 1, 2, 3],
    "host5@seed.example": [1, 2, 4],
    "host6@seed.example": [0, 5],
    "host7@seed.example": [2],
    "host8@seed.example": [3, 4, 5],
}


async def main() -> None:
    now = clock.utcnow()
    async with transaction() as s:
        users = {u.email: u for u in (await s.scalars(select(User))).all()}
        parties = (await s.scalars(select(Party).where(Party.status == PartyStatus.live).order_by(Party.title).limit(40))).all()
        # a past party for each date, hosted by host1 or host2 so the attendees above are never the host
        host_ids = {users["host1@seed.example"].id, users["host2@seed.example"].id}
        chosen = [p for p in parties if p.host_id in host_ids][: len(DAYS_AGO)]
        assert len(chosen) == len(DAYS_AGO), "not enough seed parties by host1/host2"
        for p, d in zip(chosen, DAYS_AGO, strict=True):
            p.status = PartyStatus.completed
            p.end_at = now - timedelta(days=d, hours=2)
            p.start_at = p.end_at - timedelta(hours=4)
        await s.flush()
        for email, idx in ATTENDEES.items():
            for i in idx:
                p = chosen[i]
                tier = (await s.scalars(select(TicketTier).where(TicketTier.party_id == p.id))).first()
                s.add(Booking(
                    id=uuid.uuid4(), party_id=p.id, tier_id=tier.id, guest_id=users[email].id, quantity=1,
                    amount_paise=tier.price_paise, fee_paise=0, commission_bps=0,
                    status=BookingStatus.checked_in, checked_in_at=p.start_at + timedelta(minutes=30),
                ))
    for _ in range(3):  # the job pays basic points first, then streaks and quests that read them
        await points_job.run()
    print("demo points seeded")


asyncio.run(main())
