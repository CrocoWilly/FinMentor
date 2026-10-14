"""In-process fake embedding provider — keeps the GPU out of the test path (CLAUDE.md).

Vectors are derived from a hash of the text, so they are deterministic across runs and
different texts land in near-orthogonal directions. That makes retrieval tests reproducible
*and* discriminative. Tests needing an exact similarity seed `document_chunks.embedding`
directly rather than relying on these values.
"""

import hashlib
import math

from .embedding_base import EmbeddingBatchMismatchError, EmbeddingProvider


class MockEmbeddingProvider(EmbeddingProvider):
    def __init__(self, *, dimension: int = 1024) -> None:
        self._dimension = dimension

    @property
    def name(self) -> str:
        return "mock"

    @property
    def model(self) -> str:
        return "mock-embedding"

    @property
    def dimension(self) -> int:
        return self._dimension

    def _vector(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        raw = [
            digest[i % len(digest)] ^ digest[(i * 7 + 3) % len(digest)]
            for i in range(self._dimension)
        ]
        norm = math.sqrt(sum(v * v for v in raw)) or 1.0
        return [v / norm for v in raw]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors = [self._vector(t) for t in texts]
        if len(vectors) != len(texts):  # pragma: no cover - defends the contract
            raise EmbeddingBatchMismatchError("Mock produced the wrong batch size.")
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
