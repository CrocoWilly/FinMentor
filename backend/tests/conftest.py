"""Shared test fixtures.

Tests run against a dedicated Postgres database (finmentor_test) on the Docker container,
never SQLite (we depend on pgvector and Postgres-only constraints). The schema is built by
applying the real Alembic migrations — so we test the schema we actually ship — and each
test starts from a clean slate. Auth uses the FakeVerifier, so tokens are minted locally
with no network (mirroring how MockProvider keeps the model out of the test path).

Environment must be set before app.main is imported, because the app builds its engine and
verifier from settings at import time.
"""

import os
from pathlib import Path

from sqlalchemy.engine import make_url

from app.config import Settings

# Derive the test database URL from the app's configured URL (which reads .env), swapping
# only the database name — so tests reuse the real credentials/host and never hard-code
# secrets, but write to an isolated finmentor_test database.
os.environ.pop("DATABASE_URL", None)
_base_url = make_url(Settings().database_url)
os.environ["DATABASE_URL"] = _base_url.set(database="finmentor_test").render_as_string(
    hide_password=False
)
os.environ["AUTH_PROVIDER"] = "fake"
os.environ["FAKE_JWT_SECRET"] = "fake-secret-for-tests-only-do-not-use-in-prod"
# Pin the provider too, or a local .env set to openai_compatible puts the real model in the
# test path — slow, non-deterministic, and against the no-GPU-in-tests rule (CLAUDE.md).
os.environ["LLM_PROVIDER"] = "mock"
# Same reason as LLM_PROVIDER above: a local .env set to openai_compatible would otherwise
# put the real embedding model in the test path.
os.environ["EMBEDDING_PROVIDER"] = "mock"

import httpx  # noqa: E402
import psycopg  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402

_BACKEND_DIR = Path(__file__).resolve().parent.parent

# Tables holding per-test rows; topics is seeded reference data and is left in place.
_MUTABLE_TABLES = (
    "users, learning_profiles, conversations, messages, documents, document_pages, document_chunks"
)


@pytest.fixture(scope="session", autouse=True)
def _setup_test_database() -> None:
    """Create finmentor_test if missing, then bring it to head with the real migrations."""
    url = make_url(get_settings().database_url)
    admin_dsn = url.set(database="postgres", drivername="postgresql").render_as_string(
        hide_password=False
    )
    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (url.database,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{url.database}"')

    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
async def _clean_tables():
    """After each test, wipe per-test rows so tests never see each other's data."""
    yield
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {_MUTABLE_TABLES} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
