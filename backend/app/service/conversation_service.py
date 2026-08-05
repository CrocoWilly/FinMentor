"""Conversation rules and the ownership boundary (ADR-0010).

Every read and write is scoped to current_user_id, which the caller derives from the
verified token (never the request body). A lookup that misses — whether the row does not
exist or simply is not this user's — returns the same not-found error, so ownership never
leaks the existence of another user's data.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import Conversation
from app.errors import ConversationNotFoundError
from app.pagination import decode_cursor, encode_cursor
from app.repository import conversation_repo

DEFAULT_TITLE = "新對話"


async def create_conversation(
    session: AsyncSession, user_id: uuid.UUID, title: str | None
) -> Conversation:
    """Create a conversation the user owns. title_source records where the title came from;
    model_provider/model_name stay null until a message is generated (Epic 3) — the server,
    not the client, decides them (API_SPEC §6.3)."""
    if title and title.strip():
        clean_title, title_source = title.strip(), "user"
    else:
        clean_title, title_source = DEFAULT_TITLE, "fallback"

    conversation = await conversation_repo.create(
        session, user_id=user_id, title=clean_title, title_source=title_source
    )
    await session.commit()
    await session.refresh(conversation)  # load server-generated created_at/updated_at
    return conversation


async def get_conversation(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> Conversation:
    conversation = await conversation_repo.get_owned(session, conversation_id, user_id)
    if conversation is None:
        raise ConversationNotFoundError()
    return conversation


async def list_conversations(
    session: AsyncSession, user_id: uuid.UUID, *, limit: int, cursor: str | None
) -> tuple[list[Conversation], str | None]:
    """A page of the user's conversations plus the cursor for the next page (None if last)."""
    decoded = decode_cursor(cursor) if cursor else None
    rows = await conversation_repo.list_owned(
        session, user_id=user_id, limit=limit, cursor=decoded
    )

    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor = encode_cursor(last.updated_at, last.id)
    return rows, next_cursor


async def delete_conversation(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> None:
    deleted = await conversation_repo.soft_delete(session, conversation_id, user_id)
    if not deleted:
        raise ConversationNotFoundError()
    await session.commit()
