"""message_service: ownership, idempotency, auto-title (prepare_turn)."""

import uuid

import pytest
from sqlalchemy import func, select

from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.session import async_session
from app.errors import ConversationNotFoundError, DuplicateMessageError
from app.repository import conversation_repo, user_repo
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
