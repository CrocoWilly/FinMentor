"""Real LLM over an OpenAI-compatible endpoint (Ollama / vLLM / hosted; ADR-0005).

Speaks POST /chat/completions with stream=true, parses the SSE deltas, and yields each
through OpenCC so output is Traditional Chinese. One class serves all three stages — they
differ only by base_url/api_key (config), not code. Transport failures become typed
provider errors so stream_turn can emit the right SSE code.
"""

import json
from collections.abc import AsyncIterator

import httpx

from app.providers.base import ChatMessage, LLMProvider
from app.providers.errors import LLMTimeoutError, LLMUnavailableError
from app.providers.textproc import to_traditional


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_s: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._model = model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = client or httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=timeout_s
        )

    @property
    def name(self) -> str:
        return "openai_compatible"

    async def stream_chat(
        self, messages: list[ChatMessage], *, model: str | None = None
    ) -> AsyncIterator[str]:
        payload = {
            "model": model or self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
        }
        try:
            async with self._client.stream("POST", "/chat/completions", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line.removeprefix("data: ").strip()
                    if data == "[DONE]":
                        break
                    delta = json.loads(data)["choices"][0]["delta"].get("content")
                    if delta:
                        yield to_traditional(delta)  # Traditional-Chinese guarantee (ADR-0008)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("The model took too long to respond.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError("The model endpoint is unavailable.") from exc

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get("/models")
            return resp.status_code == 200
        except httpx.HTTPError:
            return False
