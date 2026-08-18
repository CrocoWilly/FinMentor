"""message_service: ownership, idempotency, auto-title (prepare_turn)."""

import uuid

import pytest
from sqlalchemy import func, select

from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.session import async_session
from app.errors import ConversationNotFoundError, DuplicateMessageError
from app.providers.errors import LLMTimeoutError
from app.providers.mock import MockProvider
from app.repository import conversation_repo, profile_repo, user_repo
from app.service import message_service


async def _user_and_conversation(title_source: str = "fallback") -> tuple[uuid.UUID, uuid.UUID]:
    uid = uuid.uuid4()
    async with async_session() as s:
        await user_repo.upsert(s, id=uid, email=f"{uid}@example.com")
        conv = await conversation_repo.create(
            s, user_id=uid, title="新對話", title_source=title_source
        )
        await s.commit()
        return uid, conv.id


async def test_prepare_turn_persists_user_and_placeholder_and_titles():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="什麼是 ETF?",
            client_message_id=uuid.uuid4(),
        )
    async with async_session() as s:
        roles = list(
            await s.scalars(
                select(Message.role)
                .where(Message.conversation_id == conv_id)
                .order_by(Message.created_at)
            )
        )
        conv = await s.scalar(select(Conversation).where(Conversation.id == conv_id))
    assert roles == ["user", "assistant"]
    assert conv.title == "什麼是 ETF?"  # auto-titled from first message
    assert conv.title_source == "generated"
    assert prepared.content == "什麼是 ETF?"


async def test_prepare_turn_rejects_non_owner():
    _, conv_id = await _user_and_conversation()
    intruder = uuid.uuid4()
    async with async_session() as s:
        with pytest.raises(ConversationNotFoundError):
            await message_service.prepare_turn(
                s, conversation_id=conv_id, user_id=intruder, content="hi",
                client_message_id=uuid.uuid4(),
            )


async def test_prepare_turn_duplicate_raises_with_ids():
    uid, conv_id = await _user_and_conversation()
    cmid = uuid.uuid4()
    async with async_session() as s:
        first = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="q", client_message_id=cmid
        )
    async with async_session() as s:
        with pytest.raises(DuplicateMessageError) as exc:
            await message_service.prepare_turn(
                s, conversation_id=conv_id, user_id=uid, content="q", client_message_id=cmid
            )
    assert exc.value.details["user_message_id"] == str(first.user_message_id)
    assert exc.value.details["assistant_message_id"] == str(first.assistant_message_id)

    # No duplicate rows created.
    async with async_session() as s:
        count = await s.scalar(
            select(func.count()).select_from(Message).where(
                Message.conversation_id == conv_id, Message.role == "user"
            )
        )
    assert count == 1


async def test_prepare_turn_builds_llm_messages_with_profile_and_history():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        await profile_repo.upsert(
            s,
            user_id=uid,
            experience_level="beginner",
            learning_goal="investment_basics",
            preferred_style="real_life_examples",
        )
        await s.commit()
    async with async_session() as s:
        await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="第一題",
            client_message_id=uuid.uuid4(),
        )
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="第二題",
            client_message_id=uuid.uuid4(),
        )
    roles = [m.role for m in prepared.llm_messages]
    assert roles[0] == "system"
    assert "beginner" in prepared.llm_messages[0].content  # personalization
    assert prepared.llm_messages[-1].content == "第二題"  # current question
    assert any(m.content == "第一題" for m in prepared.llm_messages)  # history included


class _FailingProvider:
    name = "failing"

    async def stream_chat(self, messages, *, model=None):
        yield "ETF "
        raise RuntimeError("boom")


async def _collect(gen):
    return [ev async for ev in gen]


async def _never() -> bool:
    return False


def _after_two():
    calls = {"n": 0}

    async def check() -> bool:
        calls["n"] += 1
        return calls["n"] > 2  # disconnect after the first couple of tokens

    return check


async def test_stream_turn_completed_writes_full_text():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="q", client_message_id=uuid.uuid4()
        )
    provider = MockProvider(response="ETF", first_token_delay_ms=0, inter_token_delay_ms=0)
    async with async_session() as s:
        events = await _collect(
            message_service.stream_turn(s, provider, prepared, is_disconnected=_never)
        )
    names = [n for n, _ in events]
    assert names[0] == "start"
    assert "metadata" in names and names[-1] == "done"
    async with async_session() as s:
        msg = await s.get(Message, prepared.assistant_message_id)
    assert msg.content == "ETF"
    assert msg.status == "completed"


async def test_stream_turn_cancel_preserves_partial():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="q", client_message_id=uuid.uuid4()
        )
    provider = MockProvider(response="ETFABC", first_token_delay_ms=0, inter_token_delay_ms=0)
    async with async_session() as s:
        await _collect(
            message_service.stream_turn(s, provider, prepared, is_disconnected=_after_two())
        )
    async with async_session() as s:
        msg = await s.get(Message, prepared.assistant_message_id)
    assert msg.status == "cancelled"
    assert 0 < len(msg.content) < len("ETFABC")  # partial preserved


async def test_stream_turn_failure_marks_failed_and_keeps_user_message():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="q", client_message_id=uuid.uuid4()
        )
    async with async_session() as s:
        events = await _collect(
            message_service.stream_turn(s, _FailingProvider(), prepared, is_disconnected=_never)
        )
    assert events[-1][0] == "error"
    async with async_session() as s:
        assistant = await s.get(Message, prepared.assistant_message_id)
        user = await s.get(Message, prepared.user_message_id)
    assert assistant.status == "failed"
    assert user.status == "completed"  # user message intact


class _TimingOutProvider:
    name = "openai_compatible"

    async def stream_chat(self, messages, *, model=None):
        yield "部分"
        raise LLMTimeoutError("slow")


async def test_stream_turn_maps_provider_timeout_to_llm_timeout_code():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="q", client_message_id=uuid.uuid4()
        )
    async with async_session() as s:
        events = await _collect(
            message_service.stream_turn(s, _TimingOutProvider(), prepared, is_disconnected=_never)
        )
    name, data = events[-1]
    assert name == "error"
    assert data["code"] == "LLM_TIMEOUT"
    async with async_session() as s:
        msg = await s.get(Message, prepared.assistant_message_id)
    assert msg.status == "failed"
    assert msg.content == "部分"  # partial preserved
