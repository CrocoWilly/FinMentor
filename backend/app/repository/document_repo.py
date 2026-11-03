"""Write-side persistence for the knowledge base. Used by ingestion only; retrieval reads
through chunk_repo, which keeps the one performance-sensitive query on its own."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document import Document
from app.db.models.document_chunk import DocumentChunk
from app.db.models.document_page import DocumentPage

if TYPE_CHECKING:
    # Type-only: no repository in this codebase imports app.service at runtime, and the
    # layering is API -> Service -> Repository -> DB. Chunk is a plain value object the
    # two layers share, like Cursor in app.pagination.
    from app.service.chunking import Chunk


async def find_by_file_hash(session: AsyncSession, file_hash: str) -> Document | None:
    return await session.scalar(select(Document).where(Document.file_hash == file_hash))


async def create(
    session: AsyncSession,
    *,
    title: str,
    source_type: str,
    file_name: str,
    storage_path: str,
    file_hash: str,
    mime_type: str | None = None,
    page_count: int | None = None,
) -> Document:
    document = Document(
        title=title,
        source_type=source_type,
        file_name=file_name,
        storage_path=storage_path,
        file_hash=file_hash,
        mime_type=mime_type,
        page_count=page_count,
        processing_status="processing",
    )
    session.add(document)
    await session.flush()
    return document


async def update_source(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    title: str,
    source_type: str,
    file_name: str,
    storage_path: str,
    mime_type: str | None,
) -> None:
    """Refresh a document's identity on reindex, and mark it back to `processing`.

    The same bytes under a new filename are found by file_hash, so without this the row
    keeps the old name — and `title` is what a citation shows the user. Resetting the
    status matters too: left at `completed`, a run interrupted before mark_completed leaves
    a row claiming success with zero chunks, which nothing can detect.
    """
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(
            title=title,
            source_type=source_type,
            file_name=file_name,
            storage_path=storage_path,
            mime_type=mime_type,
            processing_status="processing",
            processing_error=None,
            updated_at=func.now(),
        )
    )


async def clear_derived(session: AsyncSession, *, document_id: uuid.UUID) -> None:
    """Drop everything derived from the source file, for --reindex."""
    await session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    await session.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))


async def insert_pages(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    pages: list[tuple[int, str, str]],
) -> None:
    """(page_number, raw_text, processing_status) per page. raw_text is kept so
    re-chunking never has to re-parse the source file."""
    session.add_all(
        DocumentPage(
            document_id=document_id,
            page_number=number,
            raw_text=raw_text,
            processing_status=status,
        )
        for number, raw_text, status in pages
    )


async def insert_chunks(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    chunks: list[Chunk],
    embeddings: list[list[float]],
    embedding_model: str,
) -> int:
    if len(chunks) != len(embeddings):
        # Positional pairing: a mismatch would attach the wrong vector to the wrong text
        # and degrade retrieval with nothing visibly failing.
        raise ValueError(f"{len(chunks)} chunks but {len(embeddings)} embeddings.")
    session.add_all(
        DocumentChunk(
            document_id=document_id,
            sequence_index=index,
            chunk_type=chunk.chunk_type,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            section_title=chunk.section_title,
            content=chunk.content,
            token_count=len(chunk.content),
            embedding=embedding,
            embedding_model=embedding_model,
        )
        for index, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
    )
    return len(chunks)


async def mark_completed(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    page_count: int | None,
    embedding_model: str,
    embedding_dimension: int,
    parser_name: str,
    parser_version: str,
) -> None:
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(
            processing_status="completed",
            processing_error=None,
            page_count=page_count,
            embedding_model=embedding_model,
            embedding_dimension=embedding_dimension,
            parser_name=parser_name,
            parser_version=parser_version,
            indexed_at=datetime.now(UTC),
            updated_at=func.now(),
        )
    )


async def mark_failed(session: AsyncSession, *, document_id: uuid.UUID, error: str) -> None:
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(processing_status="failed", processing_error=error, updated_at=func.now())
    )


async def bump_version(session: AsyncSession, *, document_id: uuid.UUID) -> None:
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(version=Document.version + 1, updated_at=func.now())
    )
