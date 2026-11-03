"""Query -> vector -> nearest chunks above the threshold.

Two behaviours matter more than the happy path. Below-threshold matches are discarded
rather than injected, because a wrong citation damages trust more than no citation
(ADR-0012). And an embedding outage returns no results instead of raising, so the turn
still answers — which is what makes ADR-0007's fault isolation real rather than stated.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.providers.embedding_base import EmbeddingProvider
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


RetrievalStatus = Literal["grounded", "no_match", "unavailable"]


@dataclass(frozen=True)
class RetrievalOutcome:
    """Why there are no chunks is not the same question as whether there are any.

    "The course material does not cover this" is a fact worth telling the student, and it
    is only knowable when the search actually ran. An embedding outage looks identical from
    the chunk list alone, and saying the same sentence then would be a lie repeated on
    every answer for as long as the outage lasted.
    """

    status: RetrievalStatus
    chunks: list[RetrievedChunk]


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|") if cell.strip()]


def _is_rule(cells: list[str]) -> bool:
    """The `| --- | --- |` row under a Markdown header carries no content."""
    return all(set(cell) <= {"-", ":"} for cell in cells)


def _preview(chunk: RetrievedChunk, limit: int) -> str:
    """A one-line preview. For a table, its header and first data row: a raw slice of the
    Markdown cuts mid-row and reads as broken punctuation (ADR-0013 asks the UI to show
    table content), and a header alone cannot tell two tables apart when they share one —
    a quarter of this corpus's table chunks do."""
    if chunk.chunk_type == "table":
        rows = [cells for line in chunk.content.splitlines() if (cells := _cells(line))]
        rows = [cells for cells in rows if not _is_rule(cells)]
        if rows:
            return " — ".join(" · ".join(cells) for cells in rows[:2])[:limit]
    return chunk.content[:limit]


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
        "preview": _preview(chunk, preview_chars),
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

    async def search(self, query: str) -> RetrievalOutcome:
        if not query.strip():
            return RetrievalOutcome("unavailable", [])
        try:
            vector = await self._embedder.embed_query(query)
            rows = await chunk_repo.search_similar(
                self._session,
                query_vector=vector,
                top_k=self._settings.retrieval_top_k,
                threshold=self._settings.retrieval_similarity_threshold,
            )
        except Exception:
            # Degrade, never fail: the user gets an answer without citations. Embedding and
            # generation are configured separately precisely so one can outlive the other
            # (ADR-0007). The catch is broad because the failure classes are not all
            # EmbeddingError — a vector-width mismatch surfaces as a DB DataError, and a
            # proxy returning an HTML error page surfaces as a JSONDecodeError. Any of
            # them escaping here would fail the whole turn. CancelledError derives from
            # BaseException, so a cancelled request still propagates.
            logger.warning("Retrieval skipped; answering without citations.", exc_info=True)
            # A failed DB statement leaves the session unusable; without this the caller's
            # next statement would fail too.
            await self._session.rollback()
            return RetrievalOutcome("unavailable", [])

        chunks = [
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

        return RetrievalOutcome("grounded" if chunks else "no_match", chunks)

    async def retrieve(self, query: str) -> list[RetrievedChunk]:
        return (await self.search(query)).chunks
