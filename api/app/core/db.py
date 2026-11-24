from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import DateTime, MetaData, event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC in and out. SQLite drops time zones, so this puts UTC back."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime; use a timezone-aware UTC value (clock.utcnow()).")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: UTCDateTime}


engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)

if engine.dialect.name == "sqlite":
    # SQLAlchemy's documented recipe: take control of BEGIN so every transaction is
    # BEGIN IMMEDIATE. Writers queue on busy_timeout instead of failing with
    # "database is locked" when a read transaction tries to become a write.
    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_connect(dbapi_conn: Any, _record: Any) -> None:
        dbapi_conn.isolation_level = None
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()

    @event.listens_for(engine.sync_engine, "begin")
    def _sqlite_begin(conn: Any) -> None:
        conn.exec_driver_sql("BEGIN IMMEDIATE")


async def create_schema(target: AsyncEngine = engine) -> None:
    """Dev only: create missing tables from the models (no migrations until the first deploy).

    It never alters existing tables, so after changing a model delete dev.db and restart.
    """
    import app.models  # noqa: F401  (registers every table on Base.metadata)

    async with target.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def transaction() -> AsyncIterator[AsyncSession]:
    """One transaction: commit on success, roll back on any error. Background jobs use this."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_session() -> AsyncIterator[AsyncSession]:
    """One transaction per request. Services only flush; this is the single place that commits."""
    async with transaction() as session:
        yield session


# scope="function" runs the commit BEFORE the response is sent. With the default scope a
# failed commit would still return 200. Always take the session through this alias, and
# return schemas built inside the endpoint (the session is closed afterwards).
DbSession = Annotated[AsyncSession, Depends(get_session, scope="function")]
