"""The knowledge-base tables: constraints that protect ingestion correctness."""

import uuid

import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document import Document
from app.db.models.document_chunk import EMBEDDING_DIM, DocumentChunk
from app.db.models.document_page import DocumentPage
from app.db.session import engine


def _document(**overrides) -> Document:
    values = {
        "title": "債券的基本概念",
        "source_type": "pdf",
        "file_name": "note5.pdf",
        "storage_path": "knowledge/note5.pdf",
        "file_hash": uuid.uuid4().hex,
        "processing_status": "processing",
    }
    values.update(overrides)
    return Document(**values)


async def _session() -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def test_document_round_trips():
    async with await _session() as s:
        doc = _document()
        s.add(doc)
        await s.commit()
        assert doc.id is not None
        assert doc.version == 1


async def test_file_hash_is_unique():
    # Makes ingestion idempotency a database guarantee, not just application logic.
    async with await _session() as s:
        shared = uuid.uuid4().hex
        s.add(_document(file_hash=shared))
        await s.commit()
        s.add(_document(file_hash=shared, file_name="renamed.pdf"))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_source_type_is_constrained():
    async with await _session() as s:
        s.add(_document(source_type="docx"))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_processing_status_is_constrained():
    async with await _session() as s:
        s.add(_document(processing_status="halfway"))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_page_number_is_unique_per_document():
    async with await _session() as s:
        doc = _document()
        s.add(doc)
        await s.commit()
        s.add(DocumentPage(document_id=doc.id, page_number=1, processing_status="completed"))
        await s.commit()
        s.add(DocumentPage(document_id=doc.id, page_number=1, processing_status="completed"))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_chunk_stores_a_1024_dim_vector_and_a_page_range():
    async with await _session() as s:
        doc = _document()
        s.add(doc)
        await s.commit()
        chunk = DocumentChunk(
            document_id=doc.id,
            sequence_index=0,
            chunk_type="text",
            page_start=10,
            page_end=12,
            content="債券的存續期間衡量價格對利率變動的敏感度。",
            embedding=[0.0] * EMBEDDING_DIM,
            embedding_model="bge-m3",
        )
        s.add(chunk)
        await s.commit()
        assert EMBEDDING_DIM == 1024
        assert len(chunk.embedding) == 1024


async def test_chunk_rejects_the_wrong_vector_width():
    # The column width is fixed at DDL time (ADR-0007); a model swap must not be silent.
    async with await _session() as s:
        doc = _document()
        s.add(doc)
        await s.commit()
        s.add(
            DocumentChunk(
                document_id=doc.id,
                sequence_index=0,
                chunk_type="text",
                content="x",
                embedding=[0.0] * 768,
                embedding_model="wrong-model",
            )
        )
        with pytest.raises(DBAPIError):
            await s.commit()


async def test_chunk_type_is_constrained_to_text_and_table():
    async with await _session() as s:
        doc = _document()
        s.add(doc)
        await s.commit()
        s.add(
            DocumentChunk(
                document_id=doc.id,
                sequence_index=0,
                chunk_type="figure_caption",
                content="x",
                embedding=[0.0] * EMBEDDING_DIM,
                embedding_model="bge-m3",
            )
        )
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_deleting_a_document_cascades_to_pages_and_chunks():
    from sqlalchemy import func, select

    async with await _session() as s:
        doc = _document()
        s.add(doc)
        await s.commit()
        s.add(DocumentPage(document_id=doc.id, page_number=1, processing_status="completed"))
        s.add(
            DocumentChunk(
                document_id=doc.id,
                sequence_index=0,
                chunk_type="text",
                content="x",
                embedding=[0.0] * EMBEDDING_DIM,
                embedding_model="bge-m3",
            )
        )
        await s.commit()
        await s.delete(doc)
        await s.commit()
        pages = await s.scalar(select(func.count()).select_from(DocumentPage))
        chunks = await s.scalar(select(func.count()).select_from(DocumentChunk))
        assert (pages, chunks) == (0, 0)
