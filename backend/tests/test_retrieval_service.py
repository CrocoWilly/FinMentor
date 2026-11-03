"""Retrieval: the threshold, the ordering, and the two ways it must not break the chat
turn — an empty index and an unreachable embedding endpoint."""

import json
import uuid
from dataclasses import replace

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.document import Document
from app.db.models.document_chunk import EMBEDDING_DIM, DocumentChunk
from app.db.session import engine
from app.providers.embedding_base import EmbeddingProvider
from app.providers.errors import EmbeddingUnavailableError
from app.service.retrieval_service import RetrievalService, to_source


def _unit(index: int) -> list[float]:
    """A one-hot vector, so cosine similarity between any two is exactly 0 and a vector
    with itself is exactly 1. Tests then control similarity instead of guessing it."""
    vector = [0.0] * EMBEDDING_DIM
    vector[index] = 1.0
    return vector


class _FixedProvider(EmbeddingProvider):
    """Returns a vector the test chose, so the threshold is asserted on exact numbers."""

    name = "fixed"
    model = "fixed"
    dimension = EMBEDDING_DIM

    def __init__(self, vector: list[float]) -> None:
        self._vector = vector

    async def embed_documents(self, texts):
        return [self._vector for _ in texts]

    async def embed_query(self, text):
        return self._vector


class _BrokenProvider(EmbeddingProvider):
    name = "broken"
    model = "broken"
    dimension = EMBEDDING_DIM

    async def embed_documents(self, texts):
        raise EmbeddingUnavailableError("endpoint down")

    async def embed_query(self, text):
        raise EmbeddingUnavailableError("endpoint down")


async def _session() -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed(session, *, vectors: list[list[float]], status: str = "completed") -> Document:
    document = Document(
        title="債券的基本概念",
        source_type="pdf",
        file_name="note5.pdf",
        storage_path="knowledge/note5.pdf",
        file_hash=uuid.uuid4().hex,
        processing_status=status,
    )
    session.add(document)
    await session.flush()
    session.add_all(
        DocumentChunk(
            document_id=document.id,
            sequence_index=index,
            chunk_type="text",
            page_start=10 + index,
            page_end=12 + index,
            content=f"chunk-{index}",
            embedding=vector,
            embedding_model="fixed",
        )
        for index, vector in enumerate(vectors)
    )
    await session.commit()
    return document


def _service(session, provider, **overrides) -> RetrievalService:
    values = {"retrieval_top_k": 3, "retrieval_similarity_threshold": 0.5}
    values.update(overrides)
    return RetrievalService(session, provider, settings=Settings(**values))


async def test_returns_the_matching_chunk_with_its_citation_fields():
    async with await _session() as s:
        document = await _seed(s, vectors=[_unit(0)])
        [hit] = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        assert hit.content == "chunk-0"
        assert hit.document_id == document.id
        assert hit.document_title == "債券的基本概念"
        assert hit.source_type == "pdf"
        assert (hit.page_start, hit.page_end) == (10, 12)
        assert hit.similarity > 0.99


async def test_orthogonal_chunks_fall_below_the_threshold():
    # Similarity is exactly 0 — the threshold decision, asserted on a number we control.
    async with await _session() as s:
        await _seed(s, vectors=[_unit(5)])
        assert await _service(s, _FixedProvider(_unit(0))).retrieve("期貨") == []


async def test_threshold_is_configurable():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(5)])
        service = _service(s, _FixedProvider(_unit(0)), retrieval_similarity_threshold=-1.0)
        assert len(await service.retrieve("期貨")) == 1


async def test_respects_top_k():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)] * 5)
        service = _service(s, _FixedProvider(_unit(0)), retrieval_top_k=3)
        assert len(await service.retrieve("債券")) == 3


async def test_results_are_ordered_most_similar_first():
    async with await _session() as s:
        # Similar but not identical: cosine against _unit(0) is 1/sqrt(1.25) = 0.894, so
        # it clears the 0.5 threshold and still ranks below the exact match. Spreading a
        # small value across every dimension instead would inflate the norm and drop the
        # similarity to 0.27 — filtered out, testing nothing about ordering.
        near = [1.0, 0.5] + [0.0] * (EMBEDDING_DIM - 2)
        await _seed(s, vectors=[near, _unit(0)])
        hits = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        assert [h.content for h in hits] == ["chunk-1", "chunk-0"]
        assert hits[0].similarity >= hits[1].similarity


async def test_chunks_of_an_incomplete_document_are_excluded():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)], status="outdated")
        assert await _service(s, _FixedProvider(_unit(0))).retrieve("債券") == []


async def test_empty_knowledge_base_returns_nothing_and_does_not_raise():
    # Review Focus 1: the day-one state, before anything has been ingested.
    async with await _session() as s:
        assert await _service(s, _FixedProvider(_unit(0))).retrieve("債券") == []


async def test_embedding_failure_degrades_to_no_results():
    # ADR-0007's fault-isolation claim, asserted rather than merely documented: an
    # embedding outage must cost citations, not the whole answer.
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        assert await _service(s, _BrokenProvider()).retrieve("債券") == []


async def test_blank_query_skips_retrieval_entirely():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        assert await _service(s, _BrokenProvider()).retrieve("   ") == []


async def test_to_source_shape_for_a_pdf():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        [hit] = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        source = to_source(hit)
        assert set(source) == {
            "chunk_id",
            "document_id",
            "document_title",
            "source_type",
            "chunk_type",
            "page_start",
            "page_end",
            "section_title",
            "preview",
            "similarity",
        }
        # JSON-serialisable: this dict goes into JSONB and over SSE.
        json.dumps(source)
        assert isinstance(source["chunk_id"], str)
        assert isinstance(source["similarity"], float)


async def test_to_source_truncates_the_preview():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        [hit] = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        long = replace(hit, content="字" * 500)
        assert len(to_source(long, preview_chars=120)["preview"]) == 120


async def test_a_table_chunk_previews_as_cells_not_raw_pipes():
    # ADR-0013 requires the UI to render a table's content in a citation preview. A 120-char
    # slice of Markdown cuts mid-row and shows "| 分類維度 | 說明 | 常見子..."; the cells
    # read as text. The rule row (---) carries no information and is dropped.
    markdown = (
        "| 分類維度 | 說明 | 常見子類別舉例 |\n"
        "| --- | --- | --- |\n"
        "| 債券發行主體 | 依據發行者 | 公債 ETF |"
    )
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        [hit] = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        table_hit = replace(hit, chunk_type="table", content=markdown)
        preview = to_source(table_hit)["preview"]
        assert "|" not in preview
        assert "---" not in preview
        assert preview == "分類維度 · 說明 · 常見子類別舉例 — 債券發行主體 · 依據發行者 · 公債 ETF"


async def test_tables_sharing_a_header_get_distinguishable_previews():
    # 32 of this corpus's 128 table chunks (25%) share a header with another table in the
    # same document — page 60 of note5 carries two bond-price tables both headed
    # "殖利率 (YTM) | 6% ... | 10%". A header-only preview renders them as two identical
    # citations, so the student sees a duplicate where there are two different tables.
    header = "| 殖利率 (YTM) | 6% | 10% |\n| --- | --- | --- |\n"
    first = header + "| 債券價格 | $1231.15 | $828.41 |"
    second = header + "| 債券價格 | $1148.77 | $878.38 |"
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        [hit] = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        one = to_source(replace(hit, chunk_type="table", content=first))["preview"]
        two = to_source(replace(hit, chunk_type="table", content=second))["preview"]
        assert one != two
        assert "$1231.15" in one
        assert "$1148.77" in two


async def test_a_text_chunk_preview_is_unchanged():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        [hit] = await _service(s, _FixedProvider(_unit(0))).retrieve("債券")
        assert to_source(hit)["preview"] == "chunk-0"


async def test_a_match_reports_grounded():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        outcome = await _service(s, _FixedProvider(_unit(0))).search("債券")
        assert outcome.status == "grounded"
        assert len(outcome.chunks) == 1


async def test_nothing_above_the_threshold_reports_no_match():
    # "The material does not cover this" is a fact worth telling the student, and it is
    # only knowable when the search actually ran.
    async with await _session() as s:
        await _seed(s, vectors=[_unit(5)])
        outcome = await _service(s, _FixedProvider(_unit(0))).search("期貨")
        assert outcome.status == "no_match"
        assert outcome.chunks == []


async def test_an_embedding_outage_reports_unavailable_not_no_match():
    # The distinction the whole status exists for: with the endpoint down we have not
    # searched, so claiming the material does not cover the question would be a lie told
    # on every answer for as long as the outage lasts.
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        outcome = await _service(s, _BrokenProvider()).search("債券")
        assert outcome.status == "unavailable"
        assert outcome.chunks == []


async def test_a_blank_query_reports_unavailable():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        assert (await _service(s, _FixedProvider(_unit(0))).search("   ")).status == "unavailable"


async def test_retrieve_still_returns_the_chunks_for_existing_callers():
    async with await _session() as s:
        await _seed(s, vectors=[_unit(0)])
        service = _service(s, _FixedProvider(_unit(0)))
        assert (await service.retrieve("債券")) == (await service.search("債券")).chunks
