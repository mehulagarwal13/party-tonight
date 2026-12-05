import itertools
import uuid
from datetime import date

from app.core import clock
from app.core.db import SessionLocal
from app.core.security import create_access_token, hash_password
from app.models.enums import ProfileStatus, Role, VerificationStatus
from app.models.profile import Profile
from app.models.user import User

PASSWORD = "password123"
_n = itertools.count(1)


async def make_user(
    *,
    email: str | None = None,
    username: str | None = None,
    role: Role = Role.user,
    dob: date = date(1998, 1, 1),
    verified: bool = False,
    is_host: bool = False,
    status: ProfileStatus = ProfileStatus.active,
    strikes: int = 0,
    phone_verified: bool = False,
    full_name: str | None = None,
) -> User:
    """Insert a user + profile directly (no HTTP). Password is PASSWORD."""
    n = next(_n)
    async with SessionLocal() as s:
        user = User(
            id=uuid.uuid4(),
            email=email or f"user{n}@example.com",
            password_hash=await hash_password(PASSWORD),
            role=role,
            phone=f"+9199{n:08d}" if phone_verified else None,
            phone_verified_at=clock.utcnow() if phone_verified else None,
            email_verified_at=clock.utcnow() if (verified or phone_verified) else None,
        )
        s.add(user)
        await s.flush()
        s.add(
            Profile(
                user_id=user.id,
                username=username or f"user{n}",
                full_name=full_name or f"User {n}",
                dob=dob,
                is_host=is_host,
                status=status,
                strikes=strikes,
                verification_status=(
                    VerificationStatus.verified if verified else VerificationStatus.none
                ),
            )
        )
        await s.commit()
    return user


def auth(user: User) -> dict[str, str]:
    """Authorization header for this user, minted with the real token function."""
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def make_trusted_host(**kw):  # type: ignore[no-untyped-def]
    """A host who has earned trust the real way: two finished, paid-out parties, each with three
    different PAYING guests checked in at the door."""
    from datetime import UTC, datetime, timedelta

    from app.models.enums import BookingStatus, PartyStatus, PayoutStatus
    from app.models.payout import Payout
    from factories.bookings import make_booking
    from factories.parties import make_party

    host = await make_user(**kw)
    for _ in range(2):
        past = datetime.now(UTC) - timedelta(days=30)
        party = await make_party(
            host, status=PartyStatus.completed, start_at=past, end_at=past + timedelta(hours=4)
        )
        for _ in range(3):
            await make_booking(
                party, await make_user(), status=BookingStatus.completed, checked_in_at=past
            )
        async with SessionLocal() as s:  # long since paid out, so payout tests do not see it
            s.add(
                Payout(
                    party_id=party.id, host_id=host.id, amount_paise=0,
                    status=PayoutStatus.released, release_after=past,
                )
            )  # fmt: skip
            await s.commit()
    return host
