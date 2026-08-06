"""Conversation endpoints over HTTP: auth, ownership 404, forged-user_id ignored,
soft delete, cursor pagination (API_SPEC §13)."""

import uuid

from tests.factories import auth_header


async def test_list_requires_auth(client):
    resp = await client.get("/api/conversations")
    assert resp.status_code == 401


async def test_create_and_list(client):
    headers = auth_header(user_id=uuid.uuid4())
    created = await client.post("/api/conversations", json={"title": "ETF basics"}, headers=headers)
    assert created.status_code == 201
    assert created.json()["title"] == "ETF basics"
    assert created.json()["title_source"] == "user"

    listed = await client.get("/api/conversations", headers=headers)
    assert listed.status_code == 200
    assert [c["title"] for c in listed.json()["items"]] == ["ETF basics"]


async def test_blank_title_falls_back(client):
    headers = auth_header(user_id=uuid.uuid4())
    resp = await client.post("/api/conversations", json={}, headers=headers)
    assert resp.status_code == 201
    assert resp.json()["title_source"] == "fallback"


async def test_forged_user_id_in_body_is_ignored(client):
    """A body user_id must never override the token identity (API_SPEC §12.4)."""
    victim = uuid.uuid4()
    attacker_headers = auth_header(user_id=uuid.uuid4())
    resp = await client.post(
        "/api/conversations",
        json={"title": "mine", "user_id": str(victim)},  # extra field, must be ignored
        headers=attacker_headers,
    )
    assert resp.status_code == 201
    # The conversation belongs to the attacker (token), not the injected victim id:
    # the victim sees nothing.
    victim_list = await client.get("/api/conversations", headers=auth_header(user_id=victim))
    assert victim_list.json()["items"] == []


async def test_other_user_gets_404_not_403(client):
    owner = auth_header(user_id=uuid.uuid4())
    intruder = auth_header(user_id=uuid.uuid4())
    conversation_id = (
        await client.post("/api/conversations", json={"title": "secret"}, headers=owner)
    ).json()["id"]

    resp = await client.get(f"/api/conversations/{conversation_id}", headers=intruder)
    assert resp.status_code == 404
    assert resp.json()["code"] == "CONVERSATION_NOT_FOUND"


async def test_delete_is_soft_and_idempotent_404(client):
    headers = auth_header(user_id=uuid.uuid4())
    conversation_id = (
        await client.post("/api/conversations", json={"title": "x"}, headers=headers)
    ).json()["id"]

    path = f"/api/conversations/{conversation_id}"
    first = await client.delete(path, headers=headers)
    assert first.status_code == 204

    # Gone from normal reads; a second delete is a not-found.
    assert (await client.get(path, headers=headers)).status_code == 404
    assert (await client.delete(path, headers=headers)).status_code == 404


async def test_cursor_pagination_over_http(client):
    headers = auth_header(user_id=uuid.uuid4())
    for i in range(5):
        await client.post("/api/conversations", json={"title": f"c{i}"}, headers=headers)

    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get("/api/conversations", params=params, headers=headers)).json()
        seen.extend(c["id"] for c in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert len(seen) == 5
    assert len(set(seen)) == 5  # no duplicates across pages


async def test_bad_cursor_is_422(client):
    resp = await client.get(
        "/api/conversations",
        params={"cursor": "not-valid"},
        headers=auth_header(user_id=uuid.uuid4()),
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"
