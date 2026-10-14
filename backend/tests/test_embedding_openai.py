"""The real embedding provider, exercised against a fake endpoint — no network, no GPU."""

import json

import httpx
import pytest

from app.providers.embedding_base import EmbeddingBatchMismatchError
from app.providers.embedding_openai import OpenAICompatibleEmbeddingProvider
from app.providers.errors import EmbeddingUnavailableError


def _provider(handler, *, dimension: int = 3) -> OpenAICompatibleEmbeddingProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test/v1")
    return OpenAICompatibleEmbeddingProvider(
        base_url="http://test/v1", model="bge-m3", dimension=dimension, client=client
    )


def _payload(*vectors: list[float]) -> dict:
    return {"data": [{"embedding": v, "index": i} for i, v in enumerate(vectors)]}


async def test_embeds_a_batch_in_input_order():
    provider = _provider(lambda req: httpx.Response(200, json=_payload([1.0, 0, 0], [0, 1.0, 0])))
    assert await provider.embed_documents(["a", "b"]) == [[1.0, 0, 0], [0, 1.0, 0]]


async def test_embed_query_returns_a_single_vector():
    provider = _provider(lambda req: httpx.Response(200, json=_payload([0, 0, 1.0])))
    assert await provider.embed_query("什麼是殖利率?") == [0, 0, 1.0]


async def test_sorts_by_index_so_a_reordered_response_is_still_correct():
    def handler(req):
        return httpx.Response(
            200,
            json={
                "data": [
                    {"embedding": [0, 1.0, 0], "index": 1},
                    {"embedding": [1.0, 0, 0], "index": 0},
                ]
            },
        )

    provider = _provider(handler)
    assert await provider.embed_documents(["a", "b"]) == [[1.0, 0, 0], [0, 1.0, 0]]


async def test_short_batch_raises_rather_than_mispairing():
    # Review Focus 2: two texts in, one vector back.
    provider = _provider(lambda req: httpx.Response(200, json=_payload([1.0, 0, 0])))
    with pytest.raises(EmbeddingBatchMismatchError):
        await provider.embed_documents(["a", "b"])


async def test_empty_batch_makes_no_request():
    def handler(req):  # pragma: no cover - must never run
        raise AssertionError("embed_documents([]) should not call the endpoint")

    assert await _provider(handler).embed_documents([]) == []


async def test_connect_error_maps_to_embedding_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(EmbeddingUnavailableError):
        await _provider(handler).embed_query("hi")


async def test_timeout_maps_to_embedding_unavailable():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(EmbeddingUnavailableError):
        await _provider(handler).embed_query("hi")


async def test_http_500_maps_to_embedding_unavailable():
    with pytest.raises(EmbeddingUnavailableError):
        await _provider(lambda req: httpx.Response(500, text="boom")).embed_query("hi")


async def test_sends_model_and_input_in_the_body():
    seen: dict = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json=_payload([1.0, 0, 0]))

    await _provider(handler).embed_query("複利")
    assert seen == {"model": "bge-m3", "input": ["複利"]}


async def test_health_check_reflects_the_endpoint():
    assert await _provider(lambda req: httpx.Response(200, json={"data": []})).health_check()

    def down(req):
        raise httpx.ConnectError("refused")

    assert await _provider(down).health_check() is False
