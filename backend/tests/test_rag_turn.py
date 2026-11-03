"""Retrieval inside the chat turn: citations before tokens, persisted, and reloadable."""

import uuid

import pytest
from sqlalchemy import text

from app.config import Settings
from app.db.models.document import Document
from app.db.models.document_chunk import EMBEDDING_DIM, DocumentChunk
from app.db.models.message import Message
from app.db.session import async_session
from app.errors import DuplicateMessageError
from app.providers.embedding_base import EmbeddingProvider
from app.providers.embedding_mock import MockEmbeddingProvider
from app.providers.mock import MockProvider
from app.repository import conversation_repo, user_repo
from app.service import message_service
from app.service.retrieval_service import RetrievalService
from tests.factories import auth_header

CHUNK_TEXT = "存續期間衡量債券價格對利率變動的敏感度。"


def _unit(index: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    vector[index] = 1.0
    return vector


class _FixedProvider(EmbeddingProvider):
    """Returns a vector the test chose, so the threshold is exercised on exact numbers."""

    name = "fixed"
    model = "fixed"
    dimension = EMBEDDING_DIM

    def __init__(self, vector: list[float]) -> None:
        self._vector = vector

    async def embed_documents(self, texts):
        return [self._vector for _ in texts]

    async def embed_query(self, text):
        return self._vector


async def _user_and_conversation() -> tuple[uuid.UUID, uuid.UUID]:
    uid = uuid.uuid4()
    async with async_session() as s:
        await user_repo.upsert(s, id=uid, email=f"{uid}@example.com")
        conv = await conversation_repo.create(
            s, user_id=uid, title="新對話", title_source="fallback"
        )
        await s.commit()
        return uid, conv.id


async def _seed_chunk(*, vector: list[float]) -> uuid.UUID:
    async with async_session() as s:
        document = Document(
            title="債券的基本概念",
            source_type="pdf",
            file_name="note5.pdf",
            storage_path="knowledge/note5.pdf",
            file_hash=uuid.uuid4().hex,
            processing_status="completed",
        )
        s.add(document)
        await s.flush()
        s.add(
            DocumentChunk(
                document_id=document.id,
                sequence_index=0,
                chunk_type="text",
                page_start=10,
                page_end=12,
                content=CHUNK_TEXT,
                embedding=vector,
                embedding_model="fixed",
            )
        )
        await s.commit()
        return document.id


def _retrieval(session, provider) -> RetrievalService:
    return RetrievalService(
        session,
        provider,
        settings=Settings(retrieval_top_k=3, retrieval_similarity_threshold=0.5),
    )


async def _drain(session, prepared) -> list[tuple[str, dict]]:
    async def never_disconnected() -> bool:
        return False

    return [
        event
        async for event in message_service.stream_turn(
            session,
            MockProvider(response="好的。"),
            prepared,
            is_disconnected=never_disconnected,
        )
    ]


async def _prepare(session, uid, conv_id, content, provider):
    return await message_service.prepare_turn(
        session,
        conversation_id=conv_id,
        user_id=uid,
        content=content,
        client_message_id=uuid.uuid4(),
        retrieval_service=_retrieval(session, provider),
    )


async def test_citation_events_arrive_before_any_token():
    # E5-8: retrieval has already finished, and with first-token latency at 32-52s this
    # gives the wait something to show.
    await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _FixedProvider(_unit(0)))
        names = [name for name, _ in await _drain(s, prepared)]
    assert names[0] == "start"
    assert names[1] == "citation"
    assert names.index("citation") < names.index("token")


async def test_citation_payload_carries_the_page_range():
    document_id = await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _FixedProvider(_unit(0)))
        events = await _drain(s, prepared)
    [citation] = [data for name, data in events if name == "citation"]
    assert citation["document_id"] == str(document_id)
    assert citation["document_title"] == "債券的基本概念"
    assert (citation["page_start"], citation["page_end"]) == (10, 12)
    assert citation["preview"].startswith("存續期間")
    assert citation["source_type"] == "pdf"


async def test_retrieved_passages_reach_the_prompt():
    await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _FixedProvider(_unit(0)))
    assert "存續期間衡量債券價格" in prepared.llm_messages[0].content


async def test_sources_are_persisted_on_the_assistant_message():
    await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _FixedProvider(_unit(0)))
        await _drain(s, prepared)
    async with async_session() as s:
        assistant = await s.get(Message, prepared.assistant_message_id)
        assert isinstance(assistant.retrieval_sources, list)
        assert assistant.retrieval_sources[0]["page_start"] == 10


async def test_below_threshold_means_no_citation_and_a_normal_answer():
    await _seed_chunk(vector=_unit(5))  # orthogonal to the query vector
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "什麼是期貨?", _FixedProvider(_unit(0)))
        assert prepared.sources == []
        assert "參考教材" not in prepared.llm_messages[0].content
        names = [name for name, _ in await _drain(s, prepared)]
    assert "citation" not in names
    assert "token" in names
    assert names[-1] == "done"
    async with async_session() as s:
        assistant = await s.get(Message, prepared.assistant_message_id)
        # [] rather than NULL: the search ran and returned nothing, which is what lets the
        # UI say "not in the course material" on reload. NULL now means we never searched.
        assert assistant.retrieval_sources == []


async def test_no_retrieval_service_behaves_exactly_as_before():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s,
            conversation_id=conv_id,
            user_id=uid,
            content="什麼是複利?",
            client_message_id=uuid.uuid4(),
        )
        assert prepared.sources == []
        names = [name for name, _ in await _drain(s, prepared)]
    assert "citation" not in names


async def test_get_messages_returns_retrieval_sources_over_http(client):
    # Review Focus 4: MessageResponse.retrieval_sources was annotated dict | None, so a
    # stored list made this endpoint 500 for every message that had citations.
    question = "存續期間是什麼?"
    # The mock embedding provider is deterministic, so seeding the chunk with its vector
    # for this exact question drives the real route to a similarity of 1.0.
    await _seed_chunk(vector=await MockEmbeddingProvider().embed_query(question))

    uid = uuid.uuid4()
    headers = auth_header(user_id=uid)
    created = await client.post("/api/conversations", json={"title": None}, headers=headers)
    conv_id = created.json()["id"]

    sent = await client.post(
        f"/api/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": question, "client_message_id": str(uuid.uuid4())},
    )
    assert sent.status_code == 200
    assert "event: citation" in sent.text

    response = await client.get(f"/api/conversations/{conv_id}/messages", headers=headers)
    assert response.status_code == 200
    assistant = [m for m in response.json()["items"] if m["role"] == "assistant"][0]
    assert assistant["retrieval_sources"][0]["document_title"] == "債券的基本概念"
    assert assistant["retrieval_sources"][0]["page_end"] == 12


class _WrongWidthProvider(EmbeddingProvider):
    """Reports 1024 but returns 768-wide vectors, so Postgres raises DataError inside the
    retrieval query — a failure class that is not an EmbeddingError."""

    name = "wrong-width"
    model = "wrong-width"
    dimension = EMBEDDING_DIM

    async def embed_documents(self, texts):
        return [[0.0] * 768 for _ in texts]

    async def embed_query(self, text):
        return [0.0] * 768


async def test_a_non_embedding_failure_degrades_and_keeps_the_user_message():
    # Epic 4's invariant: a failed turn preserves the user message. A DB-level error inside
    # retrieval is not an EmbeddingError, so it used to escape, 500 the turn, and — because
    # retrieval ran before the insert — leave nothing behind.
    await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _WrongWidthProvider())
        assert prepared.sources == []
        names = [name for name, _ in await _drain(s, prepared)]
    assert "citation" not in names
    assert "token" in names
    assert names[-1] == "done"
    async with async_session() as s:
        user_msg = await s.get(Message, prepared.user_message_id)
        assert user_msg is not None
        assert user_msg.content == "存續期間是什麼?"


async def test_a_duplicate_retry_does_not_pay_for_retrieval():
    # The 409 path should short-circuit before the embedding round-trip, which can take up
    # to EMBEDDING_TIMEOUT_S. A provider that raises if called proves it never runs.
    calls: list[str] = []

    class _Counting(EmbeddingProvider):
        name = model = "counting"
        dimension = EMBEDDING_DIM

        async def embed_documents(self, texts):
            calls.append("batch")
            return [_unit(0) for _ in texts]

        async def embed_query(self, text):
            calls.append("query")
            return _unit(0)

    uid, conv_id = await _user_and_conversation()
    cmid = uuid.uuid4()
    async with async_session() as s:
        await message_service.prepare_turn(
            s,
            conversation_id=conv_id,
            user_id=uid,
            content="第一次",
            client_message_id=cmid,
            retrieval_service=_retrieval(s, _Counting()),
        )
    before = len(calls)
    async with async_session() as s:
        with pytest.raises(DuplicateMessageError):
            await message_service.prepare_turn(
                s,
                conversation_id=conv_id,
                user_id=uid,
                content="第一次",
                client_message_id=cmid,
                retrieval_service=_retrieval(s, _Counting()),
            )
    assert len(calls) == before, "the duplicate retry embedded the query anyway"


async def test_the_start_event_reports_grounded_when_the_material_matched():
    await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _FixedProvider(_unit(0)))
        events = dict(await _drain(s, prepared))
    assert events["start"]["retrieval_status"] == "grounded"


async def test_a_question_the_material_does_not_cover_reports_no_match():
    # The status the student is shown. It is emitted on `start`, before the first token,
    # so "this part is not in your course material" is on screen during the wait rather
    # than appearing after the answer it qualifies.
    await _seed_chunk(vector=_unit(5))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "什麼是期貨?", _FixedProvider(_unit(0)))
        events = dict(await _drain(s, prepared))
    assert events["start"]["retrieval_status"] == "no_match"


async def test_an_embedding_outage_is_not_reported_as_no_match():
    # The distinction that matters: with the endpoint down, telling the student the course
    # does not cover the question would be false on every answer until the outage ended.
    await _seed_chunk(vector=_unit(0))
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await _prepare(s, uid, conv_id, "存續期間是什麼?", _WrongWidthProvider())
        events = dict(await _drain(s, prepared))
    assert events["start"]["retrieval_status"] == "unavailable"
    async with async_session() as s:
        assistant = await s.get(Message, prepared.assistant_message_id)
        assert assistant.retrieval_sources is None


async def test_no_retrieval_service_reports_unavailable():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s,
            conversation_id=conv_id,
            user_id=uid,
            content="什麼是複利?",
            client_message_id=uuid.uuid4(),
        )
        events = dict(await _drain(s, prepared))
    assert events["start"]["retrieval_status"] == "unavailable"


async def test_no_match_is_sql_null_free_and_an_empty_array_over_http(client):
    # The reload path: the browser has only this response, not the stream's start event, so
    # [] versus null is what decides whether the "not in the course material" notice comes
    # back after a refresh.
    # An explicit one-hot vector, not a mock-derived one: the mock provider hashes text
    # into a narrow cone where any two strings sit at ~0.7 cosine, so nothing it produces
    # can fall below the threshold. One-hot against a spread vector is ~0.03.
    await _seed_chunk(vector=[1.0] + [0.0] * (EMBEDDING_DIM - 1))

    uid = uuid.uuid4()
    headers = auth_header(user_id=uid)
    conv_id = (
        await client.post("/api/conversations", json={"title": None}, headers=headers)
    ).json()["id"]

    sent = await client.post(
        f"/api/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "永續期貨合約是什麼?", "client_message_id": str(uuid.uuid4())},
    )
    assert sent.status_code == 200
    assert "event: citation" not in sent.text
    assert '"retrieval_status": "no_match"' in sent.text

    response = await client.get(f"/api/conversations/{conv_id}/messages", headers=headers)
    assistant = [m for m in response.json()["items"] if m["role"] == "assistant"][0]
    # Not null: the search ran and matched nothing, which is a fact about the material.
    assert assistant["retrieval_sources"] == []


async def test_never_searched_is_stored_as_sql_null_not_json_null():
    # A JSONB column hands Python None straight through as the JSON value `null` unless it
    # is told otherwise, giving NULL two representations in the one column whose states
    # this epic made meaningful — and `WHERE retrieval_sources IS NULL` finds only one.
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s,
            conversation_id=conv_id,
            user_id=uid,
            content="什麼是複利?",
            client_message_id=uuid.uuid4(),
        )
        await _drain(s, prepared)
    async with async_session() as s:
        row = await s.execute(
            text(
                "select retrieval_sources is null as sql_null,"
                " jsonb_typeof(retrieval_sources) as jtype"
                " from messages where id = :mid"
            ),
            {"mid": prepared.assistant_message_id},
        )
        sql_null, jtype = row.one()
        assert sql_null is True
        assert jtype is None
