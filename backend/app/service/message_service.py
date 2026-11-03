"""Chat-turn orchestration and the ownership boundary (ADR-0010).

Split in two: prepare_turn does the synchronous work that can still return a normal HTTP
error (ownership 404, duplicate 409) and persists the user message + assistant placeholder;
stream_turn (Task 6) streams tokens and finalizes exactly once.
"""

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.message import Message
from app.errors import ConversationNotFoundError, DuplicateMessageError
from app.pagination import decode_cursor, encode_cursor
from app.providers.base import ChatMessage, LLMProvider
from app.providers.errors import ProviderError
from app.repository import conversation_repo, message_repo, profile_repo
from app.service import prompt
from app.service.chat import build_metadata
from app.service.retrieval_service import (
    RetrievalOutcome,
    RetrievalService,
    RetrievalStatus,
    to_source,
)

TITLE_MAX_LEN = 30
# How many prior messages are replayed to the stateless model each turn (design D10).
# Bounded so the prompt (and prefill latency on the M4) stays predictable.
HISTORY_LIMIT = 6


@dataclass
class PreparedTurn:
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    content: str
    llm_messages: list[ChatMessage]
    # Citation payloads, emitted as SSE events and persisted on the assistant message so
    # a reloaded page rebuilds the same references (design doc 6.1).
    sources: list[dict] = field(default_factory=list)
    # Distinguishes "the material does not cover this" from "we could not look".
    retrieval_status: RetrievalStatus = "unavailable"


async def prepare_turn(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    content: str,
    client_message_id: uuid.UUID,
    retrieval_service: RetrievalService | None = None,
) -> PreparedTurn:
    # Ownership: a non-owner (or missing) conversation is indistinguishable — 404.
    conversation = await conversation_repo.get_owned(session, conversation_id, user_id)
    if conversation is None:
        raise ConversationNotFoundError()

    # Read the prompt inputs BEFORE inserting this turn's user message, so the history is
    # strictly the prior turns and the current question is appended exactly once.
    profile = await profile_repo.get(session, user_id)
    history = await message_repo.recent_by_conversation(
        session, conversation_id=conversation_id, limit=HISTORY_LIMIT
    )

    # Idempotency: insert-and-catch. A retried client_message_id hits the unique constraint;
    # we roll back and report the already-created ids (design doc §6.2).
    try:
        user_message = await message_repo.insert_user_message(
            session,
            conversation_id=conversation_id,
            client_message_id=client_message_id,
            content=content,
        )
        await session.flush()
    except IntegrityError:
        await session.rollback()
        existing = await message_repo.get_user_message_by_client_id(
            session, conversation_id=conversation_id, client_message_id=client_message_id
        )
        assistant = await message_repo.get_paired_assistant(
            session, conversation_id=conversation_id, after=existing.created_at
        )
        raise DuplicateMessageError(
            user_message_id=existing.id,
            assistant_message_id=assistant.id if assistant else existing.id,
        ) from None

    assistant_placeholder = await message_repo.create_assistant_placeholder(
        session, conversation_id=conversation_id
    )
    # Read the ids out now, while the objects are live. The commit below expires them, and
    # retrieval may roll back after it, which would turn a later `.id` into a lazy load —
    # synchronous IO in an async context (MissingGreenlet).
    user_message_id = user_message.id
    assistant_message_id = assistant_placeholder.id

    # Auto-title the conversation from its first message (only if still on the default).
    if conversation.title_source == "fallback":
        await conversation_repo.update_title(
            session,
            conversation_id=conversation_id,
            title=content.strip()[:TITLE_MAX_LEN],
            title_source="generated",
        )
    else:
        await conversation_repo.bump_updated_at(session, conversation_id=conversation_id)

    await session.commit()

    # Retrieval runs *after* the commit, for two reasons. The user message is already
    # durable, so a retrieval failure costs citations rather than the turn — Epic 4's
    # invariant that a failed turn preserves the user message. And a duplicate retry has
    # already returned 409 above, so it never pays for an embedding round-trip.
    outcome = (
        await retrieval_service.search(content)
        if retrieval_service
        else RetrievalOutcome("unavailable", [])
    )
    chunks = outcome.chunks

    return PreparedTurn(
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        content=content,
        llm_messages=prompt.build_messages(profile, history, content, chunks=chunks),
        sources=[to_source(c) for c in chunks],
        retrieval_status=outcome.status,
    )


async def stream_turn(
    session: AsyncSession,
    provider: LLMProvider,
    prepared: PreparedTurn,
    *,
    is_disconnected: Callable[[], Awaitable[bool]],
    model: str | None = None,
) -> AsyncIterator[tuple[str, dict]]:
    """Stream tokens and finalize the assistant message exactly once. Three outcomes —
    completed / cancelled / failed — converge on a single finalize call (design doc §5)."""
    yield (
        "start",
        {
            "user_message_id": str(prepared.user_message_id),
            "assistant_message_id": str(prepared.assistant_message_id),
            # On `start`, so a "not in the course material" notice is on screen during
            # the first-token wait rather than after the answer it qualifies.
            "retrieval_status": prepared.retrieval_status,
        },
    )

    # Before any token: retrieval already finished, so there is nothing to wait for, and
    # it gives the user something to read during a 32-52s first-token wait (E5-8).
    for source in prepared.sources:
        yield "citation", source

    partial = ""
    tokens = 0
    start = time.monotonic()
    first_token_at: float | None = None
    status = "completed"
    error_code = "INTERNAL_ERROR"

    try:
        async for chunk in provider.stream_chat(prepared.llm_messages, model=model):
            if await is_disconnected():
                status = "cancelled"
                break
            if first_token_at is None:
                first_token_at = time.monotonic()
            tokens += 1
            partial += chunk
            yield "token", {"content": chunk}
    except ProviderError as exc:
        # Expected backend failures carry their own SSE code, so the client can tell
        # "the model is down" from "we broke" (API_SPEC §3).
        status = "failed"
        error_code = exc.code
    except Exception:
        status = "failed"

    end = time.monotonic()
    first_token_at = first_token_at or end
    metadata = build_metadata(
        provider_name=provider.name,
        model=model,
        start=start,
        first_token_at=first_token_at,
        end=end,
        tokens_generated=tokens,
    )

    # Single finalize — same write path for every outcome, only status/content differ.
    await message_repo.finalize_assistant(
        session,
        message_id=prepared.assistant_message_id,
        content=partial,
        status=status,
        provider=provider.name,
        model=model,
        ttft_ms=metadata["time_to_first_token_ms"],
        total_ms=metadata["total_latency_ms"],
        tokens=tokens,
        tps=metadata["tokens_per_second"],
        # Three states in one nullable column, so a reloaded conversation shows the
        # same notice the stream did: the citations when grounded, [] when the search
        # ran and matched nothing, NULL when it never ran. Collapsing the last two
        # would make an embedding outage indistinguishable from a question the course
        # does not cover.
        retrieval_sources=prepared.sources if prepared.retrieval_status != "unavailable" else None,
    )
    await session.commit()

    if status == "failed":
        # Never leak internals (API_SPEC §12.6); the user message is already safe.
        messages_by_code = {
            "LLM_UNAVAILABLE": "模型暫時無法使用，請稍後再試。",
            "LLM_TIMEOUT": "模型回應逾時，請重試。",
        }
        yield (
            "error",
            {
                "code": error_code,
                "message": messages_by_code.get(error_code, "The model failed to respond."),
            },
        )
        return

    if status == "completed":
        yield "metadata", metadata
    yield "done", {"assistant_message_id": str(prepared.assistant_message_id), "status": status}


async def list_messages(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int,
    cursor: str | None,
) -> tuple[list[Message], str | None]:
    conversation = await conversation_repo.get_owned(session, conversation_id, user_id)
    if conversation is None:
        raise ConversationNotFoundError()
    decoded = decode_cursor(cursor) if cursor else None
    rows = await message_repo.list_by_conversation(
        session, conversation_id=conversation_id, limit=limit, cursor=decoded
    )
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor = encode_cursor(last.created_at, last.id)
    return rows, next_cursor
