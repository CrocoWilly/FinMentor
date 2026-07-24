"""In-process fake LLM provider.

Load-bearing infrastructure, not a toy (design doc §13): it lets the frontend and the
SSE pipeline be built without a GPU, makes backend tests deterministic (a real model
answers differently every call), and — via configurable delays — imitates a real model's
timing so it can drive load-test experiment A (design doc §11.5).
"""

import asyncio
from collections.abc import AsyncIterator

from .base import ChatMessage, LLMProvider


class MockProvider(LLMProvider):
    def __init__(
        self,
        *,
        response: str,
        first_token_delay_ms: int = 0,
        inter_token_delay_ms: int = 0,
    ) -> None:
        self._response = response
        self._first_token_delay_ms = first_token_delay_ms
        self._inter_token_delay_ms = inter_token_delay_ms

    @property
    def name(self) -> str:
        return "mock"

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str | None = None,
    ) -> AsyncIterator[str]:
        # Deterministic: output depends only on the configured response, never on input,
        # so tests can assert on it exactly. One character per chunk approximates a token
        # for CJK text and gives the SSE layer many small events to stream.
        await asyncio.sleep(self._first_token_delay_ms / 1000)
        for index, char in enumerate(self._response):
            if index > 0:
                await asyncio.sleep(self._inter_token_delay_ms / 1000)
            yield char
