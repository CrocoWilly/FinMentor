"""Conversation ownership, soft delete, and cursor pagination (the ADR-0010 core)."""

import uuid

import pytest
from sqlalchemy import select

from app.auth.verifier import AuthenticatedUser
from app.db.models.conversation import Conversation
from app.db.session import async_session
from app.errors import ConversationNotFoundError
from app.service import conversation_service, user_service


async def _make_user(user_id: uuid.UUID) -> None:
    async with async_session() as s:
        await user_service.upsert_from_auth(
            s, AuthenticatedUser(id=user_id, email=f"{user_id}@example.com")
        )
        await s.commit()


async def _create(user_id: uuid.UUID, title: str) -> uuid.UUID:
    async with async_session() as s:
        conversation = await conversation_service.create_conversation(s, user_id, title)
        return conversation.id


async def test_other_user_cannot_get_and_existence_is_not_leaked():
    owner, intruder = uuid.uuid4(), uuid.uuid4()
    await _make_user(owner)
    await _make_user(intruder)
    conversation_id = await _create(owner, "owner's conversation")

    async with async_session() as s:
        assert (await conversation_service.get_conversation(s, owner, conversation_id)).id == (
            conversation_id
        )

    # Same not-found error as a genuinely missing row: the intruder cannot tell the
    # difference between "not yours" and "does not exist".
    async with async_session() as s:
        with pytest.raises(ConversationNotFoundError):
            await conversation_service.get_conversation(s, intruder, conversation_id)


async def test_soft_delete_hides_row_but_keeps_it():
    owner = uuid.uuid4()
    await _make_user(owner)
    conversation_id = await _create(owner, "to delete")

    async with async_session() as s:
        await conversation_service.delete_conversation(s, owner, conversation_id)

    async with async_session() as s:
        with pytest.raises(ConversationNotFoundError):
            await conversation_service.get_conversation(s, owner, conversation_id)
    async with async_session() as s:
        items, _ = await conversation_service.list_conversations(s, owner, limit=20, cursor=None)
        assert items == []

    # The row survives with a deleted_at stamp — soft delete preserves history.
    async with async_session() as s:
        row = await s.scalar(select(Conversation).where(Conversation.id == conversation_id))
        assert row is not None
        assert row.deleted_at is not None


async def test_deleting_another_users_conversation_is_not_found():
    owner, intruder = uuid.uuid4(), uuid.uuid4()
    await _make_user(owner)
    await _make_user(intruder)
    conversation_id = await _create(owner, "owner's")

    async with async_session() as s:
        with pytest.raises(ConversationNotFoundError):
            await conversation_service.delete_conversation(s, intruder, conversation_id)

    # Untouched for the real owner.
    async with async_session() as s:
        assert (await conversation_service.get_conversation(s, owner, conversation_id)).id == (
            conversation_id
        )


async def test_cursor_pagination_covers_every_row_once_newest_first():
    owner = uuid.uuid4()
    await _make_user(owner)
    created = [await _create(owner, f"c{i}") for i in range(5)]

    seen: list[uuid.UUID] = []
    cursor: str | None = None
    while True:
        async with async_session() as s:
            items, cursor = await conversation_service.list_conversations(
                s, owner, limit=2, cursor=cursor
            )
        seen.extend(c.id for c in items)
        if cursor is None:
            break

    assert len(seen) == 5  # no page overran
    assert set(seen) == set(created)  # every row, no gaps
    assert len(set(seen)) == 5  # no duplicates across pages
    assert seen[0] == created[-1]  # newest first
