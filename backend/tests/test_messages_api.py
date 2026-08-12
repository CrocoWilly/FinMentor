"""Message endpoints over HTTP: auth, ownership, streaming, idempotency 409, history."""

import uuid

from tests.factories import auth_header


def _sse_events(text: str) -> list[str]:
    return [
        f.split("event: ")[1].split("\n")[0]
        for f in text.split("\n\n")
        if f.startswith("event:")
    ]


async def _new_conversation(client, headers) -> str:
    resp = await client.post("/api/conversations", json={"title": None}, headers=headers)
    return resp.json()["id"]


async def test_send_message_requires_auth(client):
    resp = await client.post(
        f"/api/conversations/{uuid.uuid4()}/messages",
        json={"content": "hi", "client_message_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 401


async def test_send_to_others_conversation_is_404(client):
    owner = auth_header(user_id=uuid.uuid4())
    intruder = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, owner)
    resp = await client.post(
        f"/api/conversations/{conv_id}/messages",
        headers=intruder,
        json={"content": "hi", "client_message_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "CONVERSATION_NOT_FOUND"


async def test_send_streams_and_persists_then_history_loads(client):
    headers = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, headers)
    cmid = str(uuid.uuid4())
    resp = await client.post(
        f"/api/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "什麼是 ETF?", "client_message_id": cmid},
    )
    assert resp.status_code == 200
    names = _sse_events(resp.text)
    assert names[0] == "start"
    assert "token" in names and names[-1] == "done"

    # History reloads both messages.
    hist = await client.get(f"/api/conversations/{conv_id}/messages", headers=headers)
    assert hist.status_code == 200
    roles = [m["role"] for m in hist.json()["items"]]
    assert roles == ["user", "assistant"]
    assert hist.json()["items"][1]["status"] == "completed"


async def test_duplicate_client_message_id_returns_409(client):
    headers = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, headers)
    cmid = str(uuid.uuid4())
    body = {"content": "q", "client_message_id": cmid}
    first = await client.post(f"/api/conversations/{conv_id}/messages", headers=headers, json=body)
    assert first.status_code == 200
    dup = await client.post(f"/api/conversations/{conv_id}/messages", headers=headers, json=body)
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_MESSAGE"
    assert "user_message_id" in dup.json()["details"]


async def test_history_requires_ownership(client):
    owner = auth_header(user_id=uuid.uuid4())
    intruder = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, owner)
    resp = await client.get(f"/api/conversations/{conv_id}/messages", headers=intruder)
    assert resp.status_code == 404
