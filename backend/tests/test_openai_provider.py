"""OpenAICompatibleProvider parses OpenAI-compatible SSE, converts to Traditional, and
maps transport failures to typed provider errors — all against a fake endpoint."""

import httpx
import pytest

from app.providers.base import ChatMessage
from app.providers.errors import LLMTimeoutError, LLMUnavailableError
from app.providers.openai_compatible import OpenAICompatibleProvider

_SSE = (
    'data: {"choices":[{"delta":{"content":"投资"}}]}\n\n'
    'data: {"choices":[{"delta":{"content":"风险"}}]}\n\n'
    "data: [DONE]\n\n"
)


def _provider(handler) -> OpenAICompatibleProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test/v1")
    return OpenAICompatibleProvider(base_url="http://test/v1", model="test-model", client=client)


async def test_streams_and_converts_to_traditional():
    provider = _provider(lambda req: httpx.Response(200, text=_SSE))
    chunks = [c async for c in provider.stream_chat([ChatMessage(role="user", content="hi")])]
    assert chunks == ["投資", "風險"]  # simplified in, traditional out


async def test_connect_error_maps_to_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused")

    provider = _provider(handler)
    with pytest.raises(LLMUnavailableError):
        [c async for c in provider.stream_chat([ChatMessage(role="user", content="hi")])]


async def test_timeout_maps_to_timeout_error():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    provider = _provider(handler)
    with pytest.raises(LLMTimeoutError):
        [c async for c in provider.stream_chat([ChatMessage(role="user", content="hi")])]


async def test_health_check_true_when_endpoint_ok():
    provider = _provider(lambda req: httpx.Response(200, json={"data": []}))
    assert await provider.health_check() is True


async def test_health_check_false_when_endpoint_down():
    def handler(req):
        raise httpx.ConnectError("refused")

    provider = _provider(handler)
    assert await provider.health_check() is False
