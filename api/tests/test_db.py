import asyncio
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from app.core import clock
from app.core.db import Base, DbSession, SessionLocal, engine
from app.core.errors import ApiError, install_error_handlers


class Probe(Base):
    __tablename__ = "probe"
    id: Mapped[int] = mapped_column(primary_key=True)
    n: Mapped[int] = mapped_column(default=0)
    at: Mapped[datetime | None] = mapped_column(default=None)


@pytest.fixture(autouse=True)
async def tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        await s.execute(text("delete from probe"))
        s.add(Probe(id=1, n=0))
        await s.commit()
    yield


async def test_datetimes_round_trip_as_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    async with SessionLocal() as s:
        await s.execute(update(Probe).values(at=datetime(2026, 1, 1, 12, 0, tzinfo=ist)))
        await s.commit()
    async with SessionLocal() as s:
        got = (await s.execute(select(Probe.at))).scalar_one()
    assert got == datetime(2026, 1, 1, 6, 30, tzinfo=UTC) and got.tzinfo is not None


async def test_naive_datetime_is_rejected():
    async with SessionLocal() as s:
        with pytest.raises(Exception, match="Naive datetime"):
            await s.execute(update(Probe).values(at=datetime(2026, 1, 1)))


async def test_foreign_keys_are_enforced():
    async with SessionLocal() as s:
        with pytest.raises(IntegrityError):
            await s.execute(text("create table if not exists child (p int references probe(id))"))
            await s.execute(text("insert into child values (999)"))


async def test_parallel_writers_do_not_hit_database_is_locked():
    async def bump():
        async with SessionLocal() as s:
            await s.execute(update(Probe).values(n=Probe.n + 1))
            await s.commit()

    async def read_then_write():  # the pattern that fails without BEGIN IMMEDIATE
        async with SessionLocal() as s:
            n = (await s.execute(select(Probe.n))).scalar_one()
            await s.execute(update(Probe).values(n=Probe.n + 1))
            await s.commit()
            return n

    await asyncio.gather(*[bump() for _ in range(20)], *[read_then_write() for _ in range(20)])
    async with SessionLocal() as s:
        assert (await s.execute(select(Probe.n))).scalar_one() == 40


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/ok")
    async def ok(session: DbSession):
        await session.execute(update(Probe).values(n=5))
        return {"ok": True}

    @app.post("/fail")
    async def fail(session: DbSession):
        await session.execute(update(Probe).values(n=99))
        raise ApiError(409, "nope", "No.")

    return app


async def _n() -> int:
    async with SessionLocal() as s:
        return (await s.execute(select(Probe.n))).scalar_one()


async def test_get_session_commits_on_success_and_rolls_back_on_error():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_app()), base_url="http://t"
    ) as c:
        assert (await c.post("/ok")).status_code == 200
        assert await _n() == 5
        assert (await c.post("/fail")).status_code == 409
        assert await _n() == 5  # the 99 was rolled back


async def test_clock_can_be_frozen(monkeypatch):
    fixed = datetime(2026, 5, 1, tzinfo=UTC)
    monkeypatch.setattr(clock, "utcnow", lambda: fixed)
    assert clock.utcnow() == fixed
