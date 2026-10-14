"""Parse -> chunk -> embed -> store.

ADR-0006 keeps ingestion a CLI rather than an HTTP endpoint, but requires the CLI and the
deferred endpoint to share this service. So nothing here knows it is being run from a
terminal: no printing, no argv, no sys.exit. Outcomes come back as IngestResult.

Failure policy is the mirror image of the query path. Retrieval degrades silently when
embedding is unavailable; ingestion fails loudly, because half an index lowers recall with
nothing visibly wrong.
"""

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.document_chunk import EMBEDDING_DIM
from app.providers.embedding_base import EmbeddingProvider
from app.repository import document_repo
from app.service.chunking import (
    Chunk,
    SourceUnit,
    merge_units_into_chunks,
    serialise_table,
)
from app.service.parsing.markdown import parse_markdown
from app.service.parsing.pdf import PDF_PARSER_NAME, parse_pdf, pdf_parser_version

MARKDOWN_PARSER_NAME = "markdown-headings"
MARKDOWN_PARSER_VERSION = "1"


@dataclass(frozen=True)
class IngestResult:
    document_id: uuid.UUID | None
    status: str  # "completed" | "skipped" | "failed"
    chunks: int
    message: str


class DocumentIngestionService:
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

    async def ingest_file(self, path: Path, *, reindex: bool = False) -> IngestResult:
        suffix = path.suffix.lower()
        if suffix not in (".pdf", ".md", ".markdown"):
            raise ValueError(f"Unsupported file type: {path.suffix!r}")

        # Measured against EMBEDDING_DIM, the width the DDL actually fixed. Comparing the
        # provider's dimension to the setting it was built from is `x != x` and never
        # fires, which would let the run spend a full embedding pass before Postgres
        # rejects the first INSERT.
        if self._embedder.dimension != EMBEDDING_DIM:
            raise ValueError(
                f"Embedding dimension mismatch: provider gives "
                f"{self._embedder.dimension}, the document_chunks column is "
                f"VECTOR({EMBEDDING_DIM})."
            )

        file_bytes = path.read_bytes()
        file_hash = hashlib.sha256(file_bytes).hexdigest()

        existing = await document_repo.find_by_file_hash(self._session, file_hash)
        if existing is not None and not reindex:
            return IngestResult(
                document_id=existing.id,
                status="skipped",
                chunks=0,
                message=(
                    f"Already ingested as {existing.file_name!r} "
                    f"(version {existing.version}). Pass --reindex to rebuild."
                ),
            )

        source_type = "pdf" if suffix == ".pdf" else "markdown"
        mime_type = "application/pdf" if source_type == "pdf" else "text/markdown"
        if existing is not None:
            document_id = existing.id
            # Identity refresh and version bump only. Nothing is destroyed yet — the old
            # index has to survive a failed reindex.
            await document_repo.update_source(
                self._session,
                document_id=document_id,
                title=path.stem,
                source_type=source_type,
                file_name=path.name,
                storage_path=str(path),
                mime_type=mime_type,
            )
            await document_repo.bump_version(self._session, document_id=document_id)
        else:
            document = await document_repo.create(
                self._session,
                title=path.stem,
                source_type=source_type,
                file_name=path.name,
                storage_path=str(path),
                file_hash=file_hash,
                mime_type=mime_type,
            )
            document_id = document.id
        await self._session.commit()

        try:
            units, pages, tables = self._extract(path, source_type)
            if not units and not tables:
                raise ValueError("The file yielded no extractable text.")

            chunks = merge_units_into_chunks(
                units,
                target_chars=self._settings.chunk_target_chars,
                min_chars=self._settings.chunk_min_chars,
            )
            # Tables are never merged with prose: a table's meaning is self-contained and
            # surrounding bullets only dilute it (ADR-0013).
            chunks = chunks + tables
            if not chunks:
                raise ValueError("The file yielded no extractable text above the minimum size.")

            embeddings = await self._embed_in_batches([c.content for c in chunks])

            # Only now, with the replacement in hand and inside the transaction that
            # commits it: a failure above rolls this back and the old index stands.
            if existing is not None:
                await document_repo.clear_derived(self._session, document_id=document_id)
            if pages:
                await document_repo.insert_pages(
                    self._session, document_id=document_id, pages=pages
                )
            count = await document_repo.insert_chunks(
                self._session,
                document_id=document_id,
                chunks=chunks,
                embeddings=embeddings,
                embedding_model=self._embedder.model,
            )
            parser = (
                (PDF_PARSER_NAME, pdf_parser_version())
                if source_type == "pdf"
                else (MARKDOWN_PARSER_NAME, MARKDOWN_PARSER_VERSION)
            )
            await document_repo.mark_completed(
                self._session,
                document_id=document_id,
                page_count=len(pages) or None,
                embedding_model=self._embedder.model,
                embedding_dimension=self._embedder.dimension,
                parser_name=parser[0],
                parser_version=parser[1],
            )
            await self._session.commit()
            return IngestResult(
                document_id=document_id,
                status="completed",
                chunks=count,
                message=f"Ingested {count} chunks from {path.name}.",
            )
        except Exception as exc:
            # The document row is already committed, so roll back the partial work and
            # record why on the document itself rather than losing it to the console.
            await self._session.rollback()
            await document_repo.mark_failed(self._session, document_id=document_id, error=str(exc))
            await self._session.commit()
            return IngestResult(
                document_id=document_id, status="failed", chunks=0, message=str(exc)
            )

    def _extract(
        self, path: Path, source_type: str
    ) -> tuple[list[SourceUnit], list[tuple[int, str, str]], list[Chunk]]:
        """-> (prose units, (page_number, raw_text, status) rows, table chunks)"""
        if source_type == "markdown":
            sections = parse_markdown(path)
            units = [SourceUnit(text=s.text, section_title=s.section_title) for s in sections]
            return units, [], []

        units = []
        pages: list[tuple[int, str, str]] = []
        tables: list[Chunk] = []
        for page in parse_pdf(path):
            for grid in page.tables:
                markdown = serialise_table(grid)
                if markdown is None:  # pragma: no cover - parse_pdf already dropped these
                    continue
                tables.append(
                    Chunk(
                        content=markdown,
                        chunk_type="table",
                        page_start=page.page_number,
                        page_end=page.page_number,
                        section_title=None,
                    )
                )
            # A page with no text layer processed fine; it simply has nothing to extract.
            pages.append((page.page_number, page.text, "completed"))
            if page.text:
                units.append(SourceUnit(text=page.text, page_number=page.page_number))
        return units, pages, tables

    async def _embed_in_batches(self, texts: list[str]) -> list[list[float]]:
        size = max(1, self._settings.embedding_batch_size)
        vectors: list[list[float]] = []
        for start in range(0, len(texts), size):
            batch = texts[start : start + size]
            got = await self._embedder.embed_documents(batch)
            if len(got) != len(batch):
                raise ValueError(
                    f"Embedding batch returned {len(got)} vectors for {len(batch)} texts."
                )
            vectors.extend(got)
        return vectors
