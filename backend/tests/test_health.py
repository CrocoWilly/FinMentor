"""Health and readiness probe behaviour (API_SPEC §11, §13).

Readiness must return 503 when a dependency is down; that path is tested by faking the
database check, so the test needs no live database and cannot flake on one.
"""


async def test_health_returns_ok(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_returns_200_when_dependencies_up(client, monkeypatch):
    async def db_up() -> bool:
        return True

    monkeypatch.setattr("app.api.routes.health.check_database", db_up)

    response = await client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] is True
    assert body["checks"]["llm"] is True


async def test_ready_returns_503_when_database_down(client, monkeypatch):
    async def db_down() -> bool:
        return False

    monkeypatch.setattr("app.api.routes.health.check_database", db_down)

    response = await client.get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] is False
