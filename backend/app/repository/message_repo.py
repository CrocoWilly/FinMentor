"""Data access for messages. Pure SQL; callers (the service) supply ownership scope."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.message import Message
from app.pagination import Cursor


async def insert_user_message(
    session: AsyncSession, *, conversation_id: uuid.UUID, client_message_id: uuid.UUID, content: str
) -> Message:
    """Insert the user's message. Raises IntegrityError if (conversation_id,
    client_message_id) already exists — that is how idempotency is detected atomically."""
    message = Message(
        conversation_id=conversation_id,
        client_message_id=client_message_id,
        role="user",
        content=content,
        status="completed",
        # clock_timestamp() (real wall clock), not now() (transaction start): the user
        # message and the assistant placeholder are created in one transaction, so now()
        # would give them identical created_at and their order would tie-break on a random
        # uuid. clock_timestamp() makes each insert distinct and chronological.
        created_at=func.clock_timestamp(),
    )
    session.add(message)
    await session.flush()
    return message


async def create_assistant_placeholder(
    session: AsyncSession, *, conversation_id: uuid.UUID
) -> Message:
    message = Message(
        conversation_id=conversation_id,
        role="assistant",
        content="",
        status="streaming",
        created_at=func.clock_timestamp(),  # distinct from the user message (see above)
    )
    session.add(message)
    await session.flush()
    return message


async def finalize_assistant(
    session: AsyncSession,
    *,
    message_id: uuid.UUID,
    content: str,
    status: str,
    provider: str,
    model: str | None,
    ttft_ms: int,
    total_ms: int,
    tokens: int,
    tps: float,
    retrieval_sources: list[dict] | None = None,
) -> None:
    await session.execute(
        update(Message)
        .where(Message.id == message_id)
        .values(
            content=content,
            status=status,
            model_provider=provider,
            model_name=model,
            time_to_first_token_ms=ttft_ms,
            total_latency_ms=total_ms,
            tokens_generated=tokens,
            tokens_per_second=Decimal(str(tps)),
            retrieval_sources=retrieval_sources,
            updated_at=func.now(),
        )
    )


async def get_user_message_by_client_id(
    session: AsyncSession, *, conversation_id: uuid.UUID, client_message_id: uuid.UUID
) -> Message | None:
    return await session.scalar(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.client_message_id == client_message_id,
            Message.role == "user",
        )
    )


async def get_paired_assistant(
    session: AsyncSession, *, conversation_id: uuid.UUID, after: datetime
) -> Message | None:
    """The assistant message that follows a given user message (first assistant at or after
    the user's created_at). Used to report the existing assistant id on a duplicate."""
    return await session.scalar(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
            Message.created_at >= after,
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
        .limit(1)
    )


async def list_by_conversation(
    session: AsyncSession, *, conversation_id: uuid.UUID, limit: int, cursor: Cursor | None
) -> list[Message]:
    """One page of a conversation's messages, oldest-first. Fetches limit+1 so the service
    can tell whether more remain. The cursor walks forward in time past the last row seen."""
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if cursor is not None:
        cursor_created_at, cursor_id = cursor
        stmt = stmt.where(
            tuple_(Message.created_at, Message.id) > tuple_(cursor_created_at, cursor_id)
        )
    stmt = stmt.order_by(Message.created_at.asc(), Message.id.asc()).limit(limit + 1)
    return list(await session.scalars(stmt))


async def recent_by_conversation(
    session: AsyncSession, *, conversation_id: uuid.UUID, limit: int
) -> list[Message]:
    """The most recent `limit` messages, returned oldest-first (for prompt history)."""
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    )
    rows = list(await session.scalars(stmt))
    rows.reverse()
    return rows
