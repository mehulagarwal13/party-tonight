from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

# statement_cache_size=0: required when connecting through Supabase's pgbouncer pooler.
engine = create_async_engine(
    get_settings().database_url, pool_pre_ping=True, connect_args={"statement_cache_size": 0}
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
