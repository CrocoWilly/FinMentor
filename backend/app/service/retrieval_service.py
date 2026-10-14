"""Query -> vector -> nearest chunks above the threshold.

Two behaviours matter more than the happy path. Below-threshold matches are discarded
rather than injected, because a wrong citation damages trust more than no citation
(ADR-0012). And an embedding outage returns no results instead of raising, so the turn
still answers — which is what makes ADR-0007's fault isolation real rather than stated.
"""

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.providers.embedding_base import EmbeddingProvider
from app.providers.errors import EmbeddingError
from app.repository import chunk_repo

logger = logging.getLogger("finmentor")

PREVIEW_CHARS = 120


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    source_type: str
    chunk_type: str
    page_start: int | None
    page_end: int | None
    section_title: str | None
    content: str
    similarity: float


def to_source(chunk: RetrievedChunk, *, preview_chars: int = PREVIEW_CHARS) -> dict:
    """The JSON shape used for both the SSE citation event and messages.retrieval_sources,
    so a reloaded page rebuilds exactly what the stream showed (design doc 6.1)."""
    return {
        "chunk_id": str(chunk.chunk_id),
        "document_id": str(chunk.document_id),
        "document_title": chunk.document_title,
        "source_type": chunk.source_type,
        "chunk_type": chunk.chunk_type,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "section_title": chunk.section_title,
        "preview": chunk.content[:preview_chars],
        # Stored so the evaluation-set epic has real data to calibrate the threshold on.
        "similarity": round(float(chunk.similarity), 4),
    }


class RetrievalService:
    def __init__(
        self,
        session: AsyncSession,
        embedding_provider: EmbeddingProvider,
        *,
        settings: Settings,
    ) -> None:
        self._session = session
        self._embedder = embedding_provider
        self._settings = settings

    async def retrieve(self, query: str) -> list[RetrievedChunk]:
        if not query.strip():
            return []
        try:
            vector = await self._embedder.embed_query(query)
            rows = await chunk_repo.search_similar(
                self._session,
                query_vector=vector,
                top_k=self._settings.retrieval_top_k,
                threshold=self._settings.retrieval_similarity_threshold,
            )
        except EmbeddingError:
            # Degrade, do not fail: the user gets an answer without citations. Embedding
            # and generation are configured separately precisely so one can outlive the
            # other (ADR-0007).
            logger.warning("Retrieval skipped: the embedding provider is unavailable.")
            return []

        return [
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_title=title,
                source_type=source_type,
                chunk_type=chunk.chunk_type,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section_title=chunk.section_title,
                content=chunk.content,
                similarity=similarity,
            )
            for chunk, title, source_type, similarity in rows
        ]
