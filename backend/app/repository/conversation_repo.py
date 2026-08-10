"""Data access for conversations. Pure SQL; every query is bound to a user_id by the
caller (the service) — this layer never decides ownership, it only executes it.
"""

import uuid

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import Conversation
from app.pagination import Cursor


async def create(
    session: AsyncSession, *, user_id: uuid.UUID, title: str, title_source: str
) -> Conversation:
    conversation = Conversation(user_id=user_id, title=title, title_source=title_source)
    session.add(conversation)
    await session.flush()  # assigns id and lets the DB fill server defaults
    return conversation


async def get_owned(
    session: AsyncSession, conversation_id: uuid.UUID, user_id: uuid.UUID
) -> Conversation | None:
    """A conversation only if it belongs to this user and is not soft-deleted."""
    return await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        )
    )


async def list_owned(
    session: AsyncSession, *, user_id: uuid.UUID, limit: int, cursor: Cursor | None
) -> list[Conversation]:
    """One page of the user's live conversations, newest first. Fetches limit+1 rows so the
    service can tell whether a further page exists. Row-value comparison
    (updated_at, id) < (cursor) walks strictly past the last row seen."""
    stmt = select(Conversation).where(
        Conversation.user_id == user_id,
        Conversation.deleted_at.is_(None),
    )
    if cursor is not None:
        cursor_updated_at, cursor_id = cursor
        stmt = stmt.where(
            tuple_(Conversation.updated_at, Conversation.id)
            < tuple_(cursor_updated_at, cursor_id)
        )
    stmt = stmt.order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(limit + 1)
    return list(await session.scalars(stmt))


async def soft_delete(
    session: AsyncSession, conversation_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """Mark the conversation deleted only if this user owns a live copy. Returns whether a
    row was affected, so the service can 404 on a miss without a separate lookup."""
    result = await session.execute(
        update(Conversation)
        .where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
    )
    return result.rowcount > 0


async def update_title(
    session: AsyncSession, *, conversation_id: uuid.UUID, title: str, title_source: str
) -> None:
    await session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(title=title, title_source=title_source, updated_at=func.now())
    )


async def bump_updated_at(session: AsyncSession, *, conversation_id: uuid.UUID) -> None:
    """Move the conversation to the top of the recency-sorted list after activity."""
    await session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(updated_at=func.now())
    )
