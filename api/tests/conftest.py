import asyncio
import os
import tempfile
from datetime import datetime

import httpx
import pytest

# Real SQLite file (not :memory:) so parallel-request tests exercise real locking.
_dir = tempfile.mkdtemp(prefix="pp-test-")
# TEST_DATABASE_URL runs the whole suite on another database, e.g. Postgres:
#   postgresql+asyncpg://postgres@localhost:5433/pp_test
os.environ["DATABASE_URL"] = (
    os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{_dir}/test.db"
)
os.environ["UPLOADS_DIR"] = f"{_dir}/uploads"
os.environ["RUN_JOBS"] = "false"
os.environ["ENVIRONMENT"] = "dev"
os.environ["OTP_DEV_CODE"] = ""  # a developer .env must not leak a fixed code into the tests
os.environ["ENFORCE_TRUST_GATES"] = "false"  # tests that check the gates switch it back on
os.environ["ENFORCE_CONSENT"] = "false"  # tests of consent switch it back on
os.environ["REQUIRE_ID_EVIDENCE"] = "false"  # tests of the ID flow switch it back on

from argon2 import PasswordHasher  # noqa: E402

import app.models as _models  # noqa: E402,F401  (registers every table)
from app.core import clock, ratelimit, security  # noqa: E402
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import settings as platform_settings  # noqa: E402

security._ph = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)  # fast hashing in tests


def pytest_collection_finish(session):  # type: ignore[no-untyped-def]
    """Create tables once, after every test module (and its test-only models) is imported."""

    async def create() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)  # a database kept between runs may be stale
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    asyncio.run(create())


@pytest.fixture(autouse=True)
async def clean_db():
    """Empty every table and reset rate limits before each test."""
    ratelimit.reset_all()
    platform_settings.clear_cache()  # the fee rates are cached for 30 s; do not leak between tests
    async with SessionLocal() as s:
        for table in reversed(Base.metadata.sorted_tables):
            await s.execute(table.delete())
        await s.commit()
    yield
    # Each test runs in its own event loop. A test that makes the pool wait (50 parallel requests)
    # binds the pool's queue to that loop, so drop the pooled connections before the next test.
    await engine.dispose()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def freeze_time(monkeypatch):
    """freeze_time(datetime(2026, 5, 1, tzinfo=UTC)) pins clock.utcnow() for the test."""

    def freeze(at: datetime) -> None:
        monkeypatch.setattr(clock, "utcnow", lambda: at)

    return freeze
