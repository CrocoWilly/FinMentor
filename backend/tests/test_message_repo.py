"""message_repo: insert with per-conversation idempotency, placeholder, finalize, list."""

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.db.session import async_session
from app.repository import conversation_repo, message_repo, user_repo


async def _conversation() -> uuid.UUID:
    uid = uuid.uuid4()
    async with async_session() as s:
        await user_repo.upsert(s, id=uid, email=f"{uid}@example.com")
        conv = await conversation_repo.create(s, user_id=uid, title="t", title_source="fallback")
        await s.commit()
        return conv.id


async def test_insert_user_message_then_duplicate_raises():
    conv_id = await _conversation()
    cmid = uuid.uuid4()
    async with async_session() as s:
        msg = await message_repo.insert_user_message(
            s, conversation_id=conv_id, client_message_id=cmid, content="什麼是 ETF?"
        )
        await s.commit()
    assert msg.role == "user"
    assert msg.status == "completed"

    # Same (conversation, client_message_id) again -> unique violation.
    async with async_session() as s:
        with pytest.raises(IntegrityError):
            await message_repo.insert_user_message(
                s, conversation_id=conv_id, client_message_id=cmid, content="什麼是 ETF?"
            )
            await s.commit()


async def test_placeholder_finalize_and_list_chronological():
    conv_id = await _conversation()
    async with async_session() as s:
        await message_repo.insert_user_message(
            s, conversation_id=conv_id, client_message_id=uuid.uuid4(), content="q"
        )
        placeholder = await message_repo.create_assistant_placeholder(s, conversation_id=conv_id)
        await s.commit()
        assistant_id = placeholder.id

    async with async_session() as s:
        await message_repo.finalize_assistant(
            s, message_id=assistant_id, content="ans", status="completed",
            provider="mock", model=None, ttft_ms=10, total_ms=20, tokens=3, tps=1.5,
        )
        await s.commit()

    async with async_session() as s:
        rows = await message_repo.list_by_conversation(
            s, conversation_id=conv_id, limit=20, cursor=None
        )
    assert [m.role for m in rows] == ["user", "assistant"]  # oldest-first
    assert rows[1].content == "ans"
    assert rows[1].status == "completed"


async def test_recent_by_conversation_returns_last_n_oldest_first():
    conv_id = await _conversation()
    async with async_session() as s:
        for i in range(5):
            await message_repo.insert_user_message(
                s, conversation_id=conv_id, client_message_id=uuid.uuid4(), content=f"q{i}"
            )
        await s.commit()
    async with async_session() as s:
        rows = await message_repo.recent_by_conversation(s, conversation_id=conv_id, limit=3)
    assert [m.content for m in rows] == ["q2", "q3", "q4"]  # last 3, oldest-first
