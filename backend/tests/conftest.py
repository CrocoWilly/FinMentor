"""Shared test fixtures.

The client fixture drives the app in-process via httpx's ASGI transport — no network
socket, no running server — so route tests are fast and isolated.
"""

import httpx
import pytest

from app.main import app


@pytest.fixture
async def client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
