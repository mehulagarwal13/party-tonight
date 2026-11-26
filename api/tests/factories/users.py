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
        )
        s.add(user)
        await s.flush()
        s.add(
            Profile(
                user_id=user.id,
                username=username or f"user{n}",
                full_name=f"User {n}",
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
