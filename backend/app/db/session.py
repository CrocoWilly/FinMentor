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
#
# prepare_threshold=None disables psycopg3's automatic server-side prepared statements.
# We connect through Supavisor in transaction mode (design doc 5.11): a real Postgres
# connection is only borrowed for one transaction, so a prepared statement created on one
# connection may not exist on the next — psycopg would then raise. We keep the same setting
# locally so dev behaviour matches production. The app-side pool is deliberately small
# because Supavisor already multiplexes connections server-side.
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    connect_args={"prepare_threshold": None},
)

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
