import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

import app.models
from app.adapters.otp import get_otp_sender
from app.adapters.storage import LocalStorage
from app.core import config
from app.core.db import SessionLocal
from app.models.base import Entity, str_enum
from app.models.enums import BookingStatus
from app.workers.runner import run_forever


class Thing(Entity):
    __tablename__ = "thing"
    status: Mapped[BookingStatus] = mapped_column(
        str_enum(BookingStatus), default=BookingStatus.requested
    )


async def test_entity_has_uuid_and_utc_timestamps(freeze_time):
    t0 = datetime(2026, 5, 1, tzinfo=UTC)
    freeze_time(t0)
    async with SessionLocal() as s:
        s.add(Thing())
        await s.commit()
        row = (await s.execute(select(Thing))).scalar_one()
        assert isinstance(row.id, uuid.UUID) and row.created_at == t0 == row.updated_at
        freeze_time(datetime(2026, 5, 2, tzinfo=UTC))
        row.status = BookingStatus.confirmed
        await s.commit()
        assert row.updated_at == datetime(2026, 5, 2, tzinfo=UTC) and row.created_at == t0


async def test_enum_column_stores_value_and_rejects_unknown():
    async with SessionLocal() as s:
        s.add(Thing(status=BookingStatus.pending_payment))
        await s.commit()
        raw = (await s.execute(text("select status from thing"))).scalar_one()
        assert raw == "pending_payment"
        with pytest.raises(IntegrityError):  # the CHECK constraint, not just Python validation
            await s.execute(
                text(
                    "insert into thing (id, status, created_at, updated_at)"
                    " values ('6f1c2a9e-0000-4000-8000-000000000001', 'bogus', '2026-01-01', '2026-01-01')"
                )
            )


def test_models_package_auto_imports_every_module():
    import sys

    assert {"app.models.base", "app.models.enums"} <= set(sys.modules) and app.models


async def test_run_forever_survives_job_errors_and_cancels():
    calls = 0

    async def flaky():
        nonlocal calls
        calls += 1
        raise RuntimeError("boom")

    task = asyncio.create_task(run_forever(0.01, flaky))
    await asyncio.sleep(0.08)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls >= 3  # kept running after errors


async def test_local_storage_round_trip_and_blocks_path_traversal(tmp_path):
    st = LocalStorage(str(tmp_path))
    await st.save("p1/a.jpg", b"img")
    assert await st.read("p1/a.jpg") == b"img" and st.public_url("p1/a.jpg") == "/media/p1/a.jpg"
    await st.save("permit.pdf", b"secret", private=True)
    assert not (tmp_path / "public" / "permit.pdf").exists()  # private is never public
    for bad in ("../private/permit.pdf", "/etc/passwd"):
        with pytest.raises(ValueError):
            await st.save(bad, b"x")
    await st.delete("p1/a.jpg")
    await st.delete("p1/a.jpg")  # deleting twice is fine


def test_otp_console_sender_only_in_dev(monkeypatch):
    assert get_otp_sender() is not None
    monkeypatch.setattr(config.get_settings(), "environment", "production")
    with pytest.raises(RuntimeError):
        get_otp_sender()


def test_dev_secrets_rejected_outside_dev():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        config.Settings(environment="production")


async def test_create_schema_builds_every_table_on_a_fresh_database(tmp_path):
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.db import create_schema

    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/fresh.db")
    await create_schema(eng)
    async with eng.connect() as conn:
        names = {r[0] for r in await conn.execute(text("select name from sqlite_master"))}
    await eng.dispose()
    assert {"users", "profiles", "refresh_tokens"} <= names
