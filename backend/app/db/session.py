"""Async database engine and session factory.

Creating the engine does not open a connection — it is a lazy pool. Connections are
acquired only when a session runs a query, so importing this module never requires a
live database (tests that do not touch the DB still import cleanly).
"""

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings

settings = get_settings()

# pool_pre_ping checks a connection is alive before handing it out, avoiding errors from
# connections dropped by the server (relevant behind Supabase's pooler in production).
engine = create_async_engine(settings.database_url, pool_pre_ping=True)

async_session = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session that is always closed afterwards."""
    async with async_session() as session:
        yield session


async def check_database() -> bool:
    """True if a trivial query succeeds. Used by the readiness probe."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
