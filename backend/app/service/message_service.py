"""Chat-turn orchestration and the ownership boundary (ADR-0010).

Split in two: prepare_turn does the synchronous work that can still return a normal HTTP
error (ownership 404, duplicate 409) and persists the user message + assistant placeholder;
stream_turn (Task 6) streams tokens and finalizes exactly once.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ConversationNotFoundError, DuplicateMessageError
from app.repository import conversation_repo, message_repo

TITLE_MAX_LEN = 30


@dataclass
class PreparedTurn:
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    content: str


async def prepare_turn(
    session: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    content: str,
    client_message_id: uuid.UUID,
) -> PreparedTurn:
    # Ownership: a non-owner (or missing) conversation is indistinguishable — 404.
    conversation = await conversation_repo.get_owned(session, conversation_id, user_id)
    if conversation is None:
        raise ConversationNotFoundError()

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
    return PreparedTurn(
        user_message_id=user_message.id,
        assistant_message_id=assistant_placeholder.id,
        content=content,
    )
