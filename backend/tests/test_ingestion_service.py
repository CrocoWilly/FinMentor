"""Ingestion: idempotency, the dimension guard, and failing loudly.

Markdown fixtures throughout — the PDF path is exercised against the real corpus in
Task 13, and a synthetic PDF would test the fixture rather than the pipeline.
"""

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.document import Document
from app.db.models.document_chunk import DocumentChunk
from app.db.session import engine
from app.providers.embedding_base import EmbeddingProvider
from app.providers.embedding_mock import MockEmbeddingProvider
from app.providers.errors import EmbeddingUnavailableError
from app.service.ingestion_service import DocumentIngestionService


def _settings(**overrides) -> Settings:
    base = {"chunk_target_chars": 500, "chunk_min_chars": 40, "embedding_batch_size": 64}
    base.update(overrides)
    return Settings(**base)


def _service(session, provider=None, **overrides) -> DocumentIngestionService:
    return DocumentIngestionService(
        session, provider or MockEmbeddingProvider(), settings=_settings(**overrides)
    )


def _markdown(tmp_path: Path, name: str = "notes.md", body: str | None = None) -> Path:
    path = tmp_path / name
    path.write_text(
        body
        or (
            "# 複利\n"
            + "複利是利息再滾利息的效果。" * 10
            + "\n\n# 分散風險\n"
            + "不把雞蛋放在同一個籃子。" * 10
            + "\n"
        ),
        encoding="utf-8",
    )
    return path


class _BrokenProvider(EmbeddingProvider):
    name = "broken"
    model = "broken"
    dimension = 1024

    async def embed_documents(self, texts):
        raise EmbeddingUnavailableError("endpoint down")

    async def embed_query(self, text):
        raise EmbeddingUnavailableError("endpoint down")


class _ShortBatchProvider(MockEmbeddingProvider):
    async def embed_documents(self, texts):
        vectors = await super().embed_documents(texts)
        return vectors[:-1] if len(vectors) > 1 else vectors


async def _session() -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def test_ingests_markdown_into_chunks(tmp_path: Path):
    async with await _session() as s:
        result = await _service(s).ingest_file(_markdown(tmp_path))
        assert result.status == "completed"
        assert result.chunks >= 2
        doc = await s.scalar(select(Document))
        assert doc.processing_status == "completed"
        assert doc.source_type == "markdown"
        assert doc.embedding_model == "mock-embedding"
        assert doc.embedding_dimension == 1024
        assert doc.indexed_at is not None


async def test_chunks_carry_section_titles_and_no_page_numbers(tmp_path: Path):
    async with await _session() as s:
        await _service(s).ingest_file(_markdown(tmp_path))
        chunks = list(await s.scalars(select(DocumentChunk).order_by(DocumentChunk.sequence_index)))
        assert {c.section_title for c in chunks} == {"複利", "分散風險"}
        assert all(c.page_start is None and c.page_end is None for c in chunks)
        assert all(c.chunk_type == "text" for c in chunks)
        assert all(len(c.embedding) == 1024 for c in chunks)
        assert [c.sequence_index for c in chunks] == list(range(len(chunks)))


async def test_reingesting_the_same_file_is_a_no_op(tmp_path: Path):
    path = _markdown(tmp_path)
    async with await _session() as s:
        first = await _service(s).ingest_file(path)
        second = await _service(s).ingest_file(path)
        assert second.status == "skipped"
        assert second.document_id == first.document_id
        assert await s.scalar(select(func.count()).select_from(Document)) == 1
        count = await s.scalar(select(func.count()).select_from(DocumentChunk))
        assert count == first.chunks


async def test_same_content_under_a_different_name_is_skipped_with_a_clear_message(
    tmp_path: Path,
):
    # Review Focus 5: UNIQUE(file_hash) makes this a skip, which must not look silent.
    body = "# 複利\n" + "複利是利息再滾利息的效果。" * 10 + "\n"
    original = _markdown(tmp_path, "notes.md", body)
    async with await _session() as s:
        await _service(s).ingest_file(original)
        copy = _markdown(tmp_path, "notes-copy.md", body)
        result = await _service(s).ingest_file(copy)
        assert result.status == "skipped"
        assert "notes.md" in result.message
        assert await s.scalar(select(func.count()).select_from(Document)) == 1


async def test_reindex_rebuilds_and_bumps_the_version(tmp_path: Path):
    path = _markdown(tmp_path)
    async with await _session() as s:
        first = await _service(s).ingest_file(path)
        result = await _service(s).ingest_file(path, reindex=True)
        assert result.status == "completed"
        assert result.document_id == first.document_id
        doc = await s.scalar(select(Document))
        assert doc.version == 2
        # Rebuilt, not duplicated.
        count = await s.scalar(select(func.count()).select_from(DocumentChunk))
        assert count == first.chunks


async def test_dimension_mismatch_aborts_before_touching_the_database(tmp_path: Path):
    async with await _session() as s:
        service = _service(s, MockEmbeddingProvider(dimension=768), embedding_dimension=1024)
        with pytest.raises(ValueError, match="dimension"):
            await service.ingest_file(_markdown(tmp_path))
        assert await s.scalar(select(func.count()).select_from(Document)) == 0


async def test_embedding_failure_marks_the_document_failed(tmp_path: Path):
    # Loud, unlike the query path: half an index silently lowers recall.
    async with await _session() as s:
        result = await _service(s, _BrokenProvider()).ingest_file(_markdown(tmp_path))
        assert result.status == "failed"
        doc = await s.scalar(select(Document))
        assert doc.processing_status == "failed"
        assert "endpoint down" in (doc.processing_error or "")
        assert await s.scalar(select(func.count()).select_from(DocumentChunk)) == 0


async def test_short_embedding_batch_fails_rather_than_mispairing(tmp_path: Path):
    # Review Focus 2: vectors are paired with chunks positionally.
    async with await _session() as s:
        result = await _service(s, _ShortBatchProvider()).ingest_file(_markdown(tmp_path))
        assert result.status == "failed"
        assert await s.scalar(select(func.count()).select_from(DocumentChunk)) == 0


async def test_a_file_with_no_extractable_text_fails_with_a_useful_message(tmp_path: Path):
    empty = tmp_path / "blank.md"
    empty.write_text("\n\n", encoding="utf-8")
    async with await _session() as s:
        result = await _service(s).ingest_file(empty)
        assert result.status == "failed"
        assert "no extractable text" in result.message.lower()


async def test_unsupported_extension_is_rejected(tmp_path: Path):
    path = tmp_path / "notes.docx"
    path.write_text("x", encoding="utf-8")
    async with await _session() as s:
        with pytest.raises(ValueError, match="Unsupported"):
            await _service(s).ingest_file(path)


async def test_dimension_guard_compares_against_the_column_width_not_the_setting(
    tmp_path: Path,
):
    # Both providers take `dimension` straight from settings.embedding_dimension, so
    # comparing the two was `x != x` and the guard could never fire. The authoritative
    # width is EMBEDDING_DIM in the DDL, which is what a mismatch must be measured against.
    async with await _session() as s:
        provider = MockEmbeddingProvider(dimension=768)
        service = DocumentIngestionService(s, provider, settings=_settings(embedding_dimension=768))
        with pytest.raises(ValueError, match="dimension"):
            await service.ingest_file(_markdown(tmp_path))
        assert await s.scalar(select(func.count()).select_from(Document)) == 0


async def test_a_failing_reindex_does_not_destroy_the_existing_index(tmp_path: Path):
    # clear_derived + commit ran before the replacement existed, so Ollama going down
    # mid-reindex left the document with zero chunks and no way back without a re-run.
    path = _markdown(tmp_path)
    async with await _session() as s:
        first = await _service(s).ingest_file(path)
        assert first.chunks > 0
        result = await _service(s, _BrokenProvider()).ingest_file(path, reindex=True)
        assert result.status == "failed"
        kept = await s.scalar(select(func.count()).select_from(DocumentChunk))
        assert kept == first.chunks, "the previously working index was destroyed"


async def test_a_reindex_from_a_renamed_file_updates_the_document_identity(tmp_path: Path):
    # title is what to_source emits as document_title, which the UI renders. Keeping the
    # old one cites the user to a filename that no longer exists.
    body = "# 複利\n" + "複利是利息再滾利息的效果。" * 10 + "\n"
    async with await _session() as s:
        await _service(s).ingest_file(_markdown(tmp_path, "note-old.md", body))
        renamed = _markdown(tmp_path, "note-new.md", body)
        result = await _service(s).ingest_file(renamed, reindex=True)
        assert result.status == "completed"
        doc = await s.scalar(select(Document))
        assert doc.file_name == "note-new.md"
        assert doc.title == "note-new"
        assert doc.storage_path.endswith("note-new.md")
