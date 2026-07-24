
"""Chat SSE endpoint: happy path and failure path (API_SPEC §13).

Parses the streamed body into (event, data) pairs and asserts the lifecycle, so the test
pins the actual wire contract the frontend depends on.
"""

import json

import pytest

from app.providers.base import LLMProvider


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for frame in body.strip().split("\n\n"):
        if not frame.strip():
            continue
        lines = frame.split("\n")
        event = next(ln[len("event: ") :] for ln in lines if ln.startswith("event: "))
        data = next(ln[len("data: ") :] for ln in lines if ln.startswith("data: "))
        events.append((event, json.loads(data)))
    return events


async def test_stream_emits_full_lifecycle(client):
    response = await client.post("/api/chat/stream", json={"content": "什麼是 ETF?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(response.text)
    names = [name for name, _ in events]

    # start, then tokens, then metadata, then done — in order.
    assert names[0] == "start"
    assert names[-1] == "done"
    assert "metadata" in names

    tokens = [data["content"] for name, data in events if name == "token"]
    assert "".join(tokens)  # non-empty streamed text

    metadata = next(data for name, data in events if name == "metadata")
    assert metadata["provider"] == "mock"
    assert metadata["tokens_generated"] == len(tokens)


async def test_stream_emits_error_event_when_provider_fails(client, monkeypatch):
    class FailingProvider(LLMProvider):
        @property
        def name(self) -> str:
            return "failing"

        async def stream_chat(self, messages, *, model=None):
            raise RuntimeError("model exploded")
            yield  # pragma: no cover — makes this an async generator

    from app.main import app

    monkeypatch.setattr(app.state, "llm_provider", FailingProvider())

    response = await client.post("/api/chat/stream", json={"content": "hi"})
    events = parse_sse(response.text)
    assert ("error", {"code": "INTERNAL_ERROR", "message": "The model failed to respond."}) in [
        (name, data) for name, data in events
    ]
    # The internal exception message must not leak to the client (API_SPEC §12.6).
    assert "exploded" not in response.text


@pytest.mark.parametrize("bad", [{"content": ""}, {}, {"content": "x" * 4001}])
async def test_stream_rejects_invalid_input(client, bad):
    response = await client.post("/api/chat/stream", json=bad)
    assert response.status_code == 422
