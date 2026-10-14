"""Embedding against an OpenAI-compatible /embeddings endpoint.

Serves local Ollama (BGE-M3) in dev and a hosted endpoint later — they differ by base_url
only, the same seam as the LLM provider (ADR-0005, ADR-0007).
"""

import httpx

from .embedding_base import (
    EmbeddingBatchMismatchError,
    EmbeddingDimensionError,
    EmbeddingProvider,
)
from .errors import EmbeddingUnavailableError


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        dimension: int = 1024,
        api_key: str | None = None,
        timeout_s: float = 60.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._model = model
        self._dimension = dimension
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = client or httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=timeout_s
        )

    @property
    def name(self) -> str:
        return "openai_compatible"

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = await self._embed(texts)
        if len(vectors) != len(texts):
            raise EmbeddingBatchMismatchError(
                f"Sent {len(texts)} texts, received {len(vectors)} vectors."
            )
        wrong = next((len(v) for v in vectors if len(v) != self._dimension), None)
        if wrong is not None:
            raise EmbeddingDimensionError(
                f"Endpoint returned {wrong}-wide vectors, expected {self._dimension}. "
                f"Is {self._model!r} the model actually served at this base_url?"
            )
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        [vector] = await self.embed_documents([text])
        return vector

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = await self._client.post(
                "/embeddings", json={"model": self._model, "input": texts}
            )
            response.raise_for_status()
            data = response.json()["data"]
        except httpx.HTTPError as exc:
            raise EmbeddingUnavailableError("The embedding endpoint is unavailable.") from exc
        # The spec permits any order, so trust `index` rather than arrival order — a
        # mispaired vector is a silent retrieval-quality bug, not a visible failure.
        return [item["embedding"] for item in sorted(data, key=lambda d: d["index"])]

    async def health_check(self) -> bool:
        try:
            response = await self._client.get("/models")
            return response.status_code == 200
        except httpx.HTTPError:
            return False
