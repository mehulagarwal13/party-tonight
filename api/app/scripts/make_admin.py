"""Give an existing account the admin role: python -m app.scripts.make_admin you@example.com"""

import asyncio
import sys

from sqlalchemy import update

from app.core.db import create_schema, transaction
from app.models.enums import Role
from app.models.user import User


async def main(email: str) -> None:
    await create_schema()
    async with transaction() as session:
        result = await session.execute(
            update(User).where(User.email == email.lower()).values(role=Role.admin)
        )
    print("done" if result.rowcount else f"no account with email {email}")  # type: ignore[attr-defined]


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
