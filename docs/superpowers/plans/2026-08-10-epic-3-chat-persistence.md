# Epic 3 — Chat Persistence & Message Lifecycle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fuse Epic 1's SSE streaming with Epic 2's identity/tables so a chat turn persists — user message + assistant message — with correct lifecycle (completed / cancelled / failed), idempotency, and history reload, still over MockProvider.

**Architecture:** New endpoint `POST /api/conversations/{id}/messages` splits into a synchronous **prepare** step (ownership + idempotency + persist rows, can return 404/409 as JSON) and a streaming **turn** step (stream tokens, finalize once at the end). Ownership stays in the service layer (ADR-0010). History loads via `GET .../messages`. All layers follow API → Service → Repository → DB.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 async, psycopg3, Pydantic, pytest; Next.js/React/TypeScript/TanStack Query on the frontend.

## Global Constraints

- **Business logic never in route handlers** — handlers parse/validate/shape only (CLAUDE.md).
- **Ownership enforced in the service layer**, derived from the verified token, never the request body (ADR-0010, API_SPEC §12.4).
- **LLM access only via the provider abstraction** — never import a vendor SDK; the endpoint reads `request.app.state.llm_provider`.
- **User-facing model output is Traditional Chinese**; SSE payloads use `ensure_ascii=False` (already handled by `app/sse.py`).
- **Test DB is Postgres + pgvector via Docker** (`finmentor_test`), never SQLite; schema built by running Alembic migrations; each test cleaned afterward. Reuse Epic 2's `tests/conftest.py` and `tests/factories.py`.
- **No AI attribution** on any commit, PR, code, or doc (CLAUDE.md).
- **Python** managed by `uv` (`uv run ...`); line length 100; ruff select `E,F,I,UP,B`. **JS** by `pnpm`.
- **Still MockProvider** — real LLM is Epic 4; RAG retrieval/citation content is Epic 5 (the `retrieval_sources` column and pipeline are wired now, value stays null).

---

## File Structure

**Backend**
- Modify `app/service/chat.py` — extract `build_metadata(...)` helper (DRY: shared by the Epic 1 anonymous stream and the new turn).
- Modify `app/errors.py` — add `DuplicateMessageError` (409, carries existing ids).
- Create `app/repository/message_repo.py` — pure SQL for messages.
- Modify `app/repository/conversation_repo.py` — add `update_title(...)` and `bump_updated_at(...)`.
- Create `app/service/message_service.py` — `prepare_turn(...)` and `stream_turn(...)`; ownership + idempotency + lifecycle.
- Create `app/schemas/message.py` — `SendMessageRequest`, `MessageResponse`, `MessageList`.
- Create `app/api/routes/messages.py` — `POST` (stream) + `GET` (history); register in `app/main.py`.
- Modify `app/main.py` — include the messages router.
- Tests: `tests/test_message_repo.py`, `tests/test_message_service.py`, `tests/test_messages_api.py`.

**Frontend**
- Modify `lib/chat-stream.ts` — POST the new endpoint, attach token + `client_message_id`, keep frame parsing.
- Create `hooks/use-conversations.ts` — list/create/delete via TanStack Query.
- Create `hooks/use-messages.ts` — load a conversation's history.
- Rewrite `components/chat.tsx` — sidebar + conversation binding + send + auto-title refresh.
- Modify `app/page.tsx` — unchanged gate; renders the reworked `<Chat/>`.

---

## Task 1: Extract `build_metadata` helper (DRY refactor)

**Files:**
- Modify: `app/service/chat.py`
- Test: `tests/test_chat_stream.py` (existing — must stay green)

**Interfaces:**
- Produces: `build_metadata(*, provider_name: str, model: str | None, start: float, first_token_at: float, end: float, tokens_generated: int) -> dict` — returns the exact metadata dict shape (`provider, model, time_to_first_token_ms, total_latency_ms, tokens_generated, tokens_per_second`).

- [ ] **Step 1: Add the helper and use it in `stream_chat_events`**

In `app/service/chat.py`, add above `stream_chat_events`:

```python
def build_metadata(
    *,
    provider_name: str,
    model: str | None,
    start: float,
    first_token_at: float,
    end: float,
    tokens_generated: int,
) -> dict:
    """The metadata payload reported after a turn (API_SPEC §7.2). Shared by the anonymous
    Epic 1 stream and the persisted Epic 3 turn so the shape stays identical."""
    generation_seconds = end - first_token_at
    return {
        "provider": provider_name,
        "model": model,
        "time_to_first_token_ms": int((first_token_at - start) * 1000),
        "total_latency_ms": int((end - start) * 1000),
        "tokens_generated": tokens_generated,
        "tokens_per_second": round(tokens_generated / generation_seconds, 2)
        if generation_seconds > 0
        else 0.0,
    }
```

Then replace the inline metadata dict in `stream_chat_events` with:

```python
    yield "metadata", build_metadata(
        provider_name=provider.name,
        model=model,
        start=start,
        first_token_at=first_token_at,
        end=end,
        tokens_generated=tokens_generated,
    )
```

- [ ] **Step 2: Run the existing chat-stream tests to verify no regression**

Run: `cd backend && uv run pytest tests/test_chat_stream.py -v`
Expected: PASS (all lifecycle/metadata assertions unchanged).

- [ ] **Step 3: Commit**

```bash
git add backend/app/service/chat.py
git commit -m "refactor(chat): extract build_metadata helper for reuse"
```

---

## Task 2: `DuplicateMessageError`

**Files:**
- Modify: `app/errors.py`
- Test: covered via Task 5/7 (no standalone test needed — trivial data class)

**Interfaces:**
- Produces: `DuplicateMessageError(user_message_id: uuid.UUID, assistant_message_id: uuid.UUID)` — `code="DUPLICATE_MESSAGE"`, `status_code=409`, with `details={"user_message_id": ..., "assistant_message_id": ...}`.

- [ ] **Step 1: Add the error class**

Append to `app/errors.py`:

```python
class DuplicateMessageError(AppError):
    # A retried client_message_id (design doc §6.2): return 409 with the ids of the
    # already-created messages so the client can fetch the existing result via GET.
    code = "DUPLICATE_MESSAGE"
    status_code = 409
    default_message = "This message was already submitted."

    def __init__(self, user_message_id, assistant_message_id) -> None:
        super().__init__(
            details={
                "user_message_id": str(user_message_id),
                "assistant_message_id": str(assistant_message_id),
            }
        )
```

- [ ] **Step 2: Verify it imports**

Run: `cd backend && uv run python -c "from app.errors import DuplicateMessageError; print('ok')"`
Expected: `ok`

- [ ] **Step 3: Commit**

```bash
git add backend/app/errors.py
git commit -m "feat(errors): add DuplicateMessageError (409 with existing ids)"
```

---

## Task 3: `message_repo` — message data access

**Files:**
- Create: `app/repository/message_repo.py`
- Test: `tests/test_message_repo.py`

**Interfaces:**
- Consumes: `Message` (`app/db/models/message.py`), `pagination.Cursor` / `decode_cursor` / `encode_cursor` (`app/pagination.py`).
- Produces:
  - `insert_user_message(session, *, conversation_id, client_message_id, content) -> Message` (role=user, status=completed; raises `sqlalchemy.exc.IntegrityError` on duplicate `(conversation_id, client_message_id)`)
  - `create_assistant_placeholder(session, *, conversation_id) -> Message` (role=assistant, status=streaming, content="")
  - `finalize_assistant(session, *, message_id, content, status, provider, model, ttft_ms, total_ms, tokens, tps) -> None`
  - `get_user_message_by_client_id(session, *, conversation_id, client_message_id) -> Message | None`
  - `get_paired_assistant(session, *, conversation_id, after) -> Message | None`
  - `list_by_conversation(session, *, conversation_id, limit, cursor) -> list[Message]` (chronological, oldest-first, `limit+1` rows)

- [ ] **Step 1: Write the failing test**

Create `tests/test_message_repo.py`:

```python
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_message_repo.py -v`
Expected: FAIL with `ModuleNotFoundError` / `AttributeError` (message_repo functions missing).

- [ ] **Step 3: Write the implementation**

Create `app/repository/message_repo.py`:

```python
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
    )
    session.add(message)
    await session.flush()
    return message


async def create_assistant_placeholder(
    session: AsyncSession, *, conversation_id: uuid.UUID
) -> Message:
    message = Message(
        conversation_id=conversation_id, role="assistant", content="", status="streaming"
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
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_message_repo.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/repository/message_repo.py backend/tests/test_message_repo.py
git commit -m "feat(messages): add message_repo with atomic idempotent insert and paging"
```

---

## Task 4: `conversation_repo` — title update and updated_at bump

**Files:**
- Modify: `app/repository/conversation_repo.py`
- Test: `tests/test_message_repo.py` (add a case) or a new small test — use `tests/test_conversation_extras.py`

**Interfaces:**
- Produces:
  - `update_title(session, *, conversation_id, title, title_source) -> None`
  - `bump_updated_at(session, *, conversation_id) -> None`

- [ ] **Step 1: Write the failing test**

Create `tests/test_conversation_extras.py`:

```python
"""conversation_repo title/updated_at helpers used by the chat turn."""

import uuid

from sqlalchemy import select

from app.db.models.conversation import Conversation
from app.db.session import async_session
from app.repository import conversation_repo, user_repo


async def _conversation(title_source: str) -> uuid.UUID:
    uid = uuid.uuid4()
    async with async_session() as s:
        await user_repo.upsert(s, id=uid, email=f"{uid}@example.com")
        conv = await conversation_repo.create(s, user_id=uid, title="新對話", title_source=title_source)
        await s.commit()
        return conv.id


async def test_update_title():
    conv_id = await _conversation("fallback")
    async with async_session() as s:
        await conversation_repo.update_title(
            s, conversation_id=conv_id, title="什麼是 ETF?", title_source="generated"
        )
        await s.commit()
    async with async_session() as s:
        conv = await s.scalar(select(Conversation).where(Conversation.id == conv_id))
    assert conv.title == "什麼是 ETF?"
    assert conv.title_source == "generated"
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_conversation_extras.py -v`
Expected: FAIL with `AttributeError: module 'app.repository.conversation_repo' has no attribute 'update_title'`.

- [ ] **Step 3: Write the implementation**

Append to `app/repository/conversation_repo.py` (it already imports `func`, `update`):

```python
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
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_conversation_extras.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/repository/conversation_repo.py backend/tests/test_conversation_extras.py
git commit -m "feat(conversations): add title update and updated_at bump helpers"
```

---

## Task 5: `message_service.prepare_turn` — ownership, idempotency, persist, auto-title

**Files:**
- Create: `app/service/message_service.py`
- Test: `tests/test_message_service.py`

**Interfaces:**
- Consumes: `conversation_repo.get_owned`, `conversation_repo.update_title`, `conversation_repo.bump_updated_at`, `message_repo.*`, `ConversationNotFoundError`, `DuplicateMessageError`.
- Produces:
  - `@dataclass PreparedTurn(user_message_id: uuid.UUID, assistant_message_id: uuid.UUID, content: str)`
  - `prepare_turn(session, *, conversation_id, user_id, content, client_message_id) -> PreparedTurn` (raises `ConversationNotFoundError` / `DuplicateMessageError`)
  - `TITLE_MAX_LEN = 30`

- [ ] **Step 1: Write the failing test**

Create `tests/test_message_service.py`:

```python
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
        conv = await conversation_repo.create(s, user_id=uid, title="新對話", title_source=title_source)
        await s.commit()
        return uid, conv.id


async def test_prepare_turn_persists_user_and_placeholder_and_titles():
    uid, conv_id = await _user_and_conversation()
    async with async_session() as s:
        prepared = await message_service.prepare_turn(
            s, conversation_id=conv_id, user_id=uid, content="什麼是 ETF?", client_message_id=uuid.uuid4()
        )
    async with async_session() as s:
        roles = list(
            await s.scalars(
                select(Message.role).where(Message.conversation_id == conv_id).order_by(Message.created_at)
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
                s, conversation_id=conv_id, user_id=intruder, content="hi", client_message_id=uuid.uuid4()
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_message_service.py -v`
Expected: FAIL (`message_service` / `prepare_turn` missing).

- [ ] **Step 3: Write the implementation**

Create `app/service/message_service.py`:

```python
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
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_message_service.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/service/message_service.py backend/tests/test_message_service.py
git commit -m "feat(messages): prepare_turn — ownership, atomic idempotency, auto-title"
```

---

## Task 6: `message_service.stream_turn` — stream and finalize (completed/cancelled/failed)

**Files:**
- Modify: `app/service/message_service.py`
- Test: `tests/test_message_service.py` (add cases)

**Interfaces:**
- Consumes: `PreparedTurn`, `message_repo.finalize_assistant`, `LLMProvider` / `ChatMessage` (`app/providers/base.py`), `build_metadata` (`app/service/chat.py`).
- Produces: `stream_turn(session, provider, prepared, *, is_disconnected) -> AsyncIterator[tuple[str, dict]]` where `is_disconnected` is an async callable returning `bool`. Yields `("start"|"token"|"metadata"|"done"|"error", payload)` and finalizes the assistant message exactly once.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_message_service.py`:

```python
from app.db.session import async_session as _s  # noqa: E402  (alias for readability)
from app.providers.base import ChatMessage  # noqa: E402
from app.providers.mock import MockProvider  # noqa: E402


class _FailingProvider:
    name = "failing"

    async def stream_chat(self, messages, *, model=None):
        yield "ETF "
        raise RuntimeError("boom")


async def _collect(gen):
    return [ev async for ev in gen]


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


async def _never() -> bool:
    return False


def _after_two():
    calls = {"n": 0}

    async def check() -> bool:
        calls["n"] += 1
        return calls["n"] > 2  # disconnect after the first couple of tokens

    return check
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_message_service.py -k stream_turn -v`
Expected: FAIL (`stream_turn` missing).

- [ ] **Step 3: Write the implementation**

Append to `app/service/message_service.py` (add imports at top: `import time`, `from collections.abc import AsyncIterator, Awaitable, Callable`, `from app.providers.base import ChatMessage, LLMProvider`, `from app.service.chat import build_metadata`):

```python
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
    yield "start", {
        "user_message_id": str(prepared.user_message_id),
        "assistant_message_id": str(prepared.assistant_message_id),
    }

    partial = ""
    tokens = 0
    start = time.monotonic()
    first_token_at: float | None = None
    status = "completed"

    try:
        async for chunk in provider.stream_chat(
            [ChatMessage(role="user", content=prepared.content)], model=model
        ):
            if await is_disconnected():
                status = "cancelled"
                break
            if first_token_at is None:
                first_token_at = time.monotonic()
            tokens += 1
            partial += chunk
            yield "token", {"content": chunk}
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
    )
    await session.commit()

    if status == "failed":
        # Never leak internals (API_SPEC §12.6); the user message is already safe.
        yield "error", {"code": "INTERNAL_ERROR", "message": "The model failed to respond."}
        return

    if status == "completed":
        yield "metadata", metadata
    yield "done", {"assistant_message_id": str(prepared.assistant_message_id), "status": status}
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_message_service.py -v`
Expected: PASS (6 tests total).

- [ ] **Step 5: Commit**

```bash
git add backend/app/service/message_service.py backend/tests/test_message_service.py
git commit -m "feat(messages): stream_turn — completed/cancelled/failed converge on one finalize"
```

---

## Task 7: HTTP endpoints — POST (stream) and GET (history)

**Files:**
- Create: `app/schemas/message.py`
- Create: `app/api/routes/messages.py`
- Modify: `app/main.py` (register router)
- Modify: `app/service/message_service.py` (add `list_messages` service wrapper)
- Test: `tests/test_messages_api.py`

**Interfaces:**
- Consumes: `CurrentUser`, `SessionDep` (`app/api/deps.py`), `format_sse` (`app/sse.py`), `prepare_turn`, `stream_turn`, `conversation_repo.get_owned`, `message_repo.list_by_conversation`, `pagination.encode_cursor` / `decode_cursor`.
- Produces:
  - `SendMessageRequest(content: str, client_message_id: uuid.UUID)`
  - `MessageResponse` (id, role, content, status, retrieval_sources, model_provider, model_name, time_to_first_token_ms, total_latency_ms, tokens_generated, tokens_per_second, created_at)
  - `MessageList(items, next_cursor)`
  - `message_service.list_messages(session, *, conversation_id, user_id, limit, cursor) -> tuple[list[Message], str | None]`
  - Routes `POST /api/conversations/{id}/messages`, `GET /api/conversations/{id}/messages`

- [ ] **Step 1: Write the failing test**

Create `tests/test_messages_api.py`:

```python
"""Message endpoints over HTTP: auth, ownership, streaming, idempotency 409, history."""

import uuid

from tests.factories import auth_header


def _sse_events(text: str) -> list[str]:
    return [f.split("event: ")[1].split("\n")[0] for f in text.split("\n\n") if f.startswith("event:")]


async def _new_conversation(client, headers) -> str:
    resp = await client.post("/api/conversations", json={"title": None}, headers=headers)
    return resp.json()["id"]


async def test_send_message_requires_auth(client):
    resp = await client.post("/api/conversations/%s/messages" % uuid.uuid4(), json={
        "content": "hi", "client_message_id": str(uuid.uuid4())
    })
    assert resp.status_code == 401


async def test_send_to_others_conversation_is_404(client):
    owner = auth_header(user_id=uuid.uuid4())
    intruder = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, owner)
    resp = await client.post(f"/api/conversations/{conv_id}/messages", headers=intruder, json={
        "content": "hi", "client_message_id": str(uuid.uuid4())
    })
    assert resp.status_code == 404
    assert resp.json()["code"] == "CONVERSATION_NOT_FOUND"


async def test_send_streams_and_persists_then_history_loads(client):
    headers = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, headers)
    cmid = str(uuid.uuid4())
    resp = await client.post(f"/api/conversations/{conv_id}/messages", headers=headers, json={
        "content": "什麼是 ETF?", "client_message_id": cmid
    })
    assert resp.status_code == 200
    names = _sse_events(resp.text)
    assert names[0] == "start"
    assert "token" in names and names[-1] == "done"

    # History reloads both messages.
    hist = await client.get(f"/api/conversations/{conv_id}/messages", headers=headers)
    assert hist.status_code == 200
    roles = [m["role"] for m in hist.json()["items"]]
    assert roles == ["user", "assistant"]
    assert hist.json()["items"][1]["status"] == "completed"


async def test_duplicate_client_message_id_returns_409(client):
    headers = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, headers)
    cmid = str(uuid.uuid4())
    body = {"content": "q", "client_message_id": cmid}
    first = await client.post(f"/api/conversations/{conv_id}/messages", headers=headers, json=body)
    assert first.status_code == 200
    dup = await client.post(f"/api/conversations/{conv_id}/messages", headers=headers, json=body)
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_MESSAGE"
    assert "user_message_id" in dup.json()["details"]


async def test_history_requires_ownership(client):
    owner = auth_header(user_id=uuid.uuid4())
    intruder = auth_header(user_id=uuid.uuid4())
    conv_id = await _new_conversation(client, owner)
    resp = await client.get(f"/api/conversations/{conv_id}/messages", headers=intruder)
    assert resp.status_code == 404
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_messages_api.py -v`
Expected: FAIL (routes 404 / not registered).

- [ ] **Step 3: Add the `list_messages` service wrapper**

Append to `app/service/message_service.py` (add `from app.pagination import decode_cursor, encode_cursor` and `from app.db.models.message import Message` to imports):

```python
async def list_messages(
    session: AsyncSession, *, conversation_id: uuid.UUID, user_id: uuid.UUID, limit: int, cursor: str | None
) -> tuple[list["Message"], str | None]:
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
```

- [ ] **Step 4: Write the schema**

Create `app/schemas/message.py`:

```python
"""Request/response DTOs for messages."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    client_message_id: uuid.UUID


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    status: str
    retrieval_sources: dict | None
    model_provider: str | None
    model_name: str | None
    time_to_first_token_ms: int | None
    total_latency_ms: int | None
    tokens_generated: int | None
    tokens_per_second: Decimal | None
    created_at: datetime


class MessageList(BaseModel):
    items: list[MessageResponse]
    next_cursor: str | None
```

- [ ] **Step 5: Write the routes**

Create `app/api/routes/messages.py`:

```python
"""Message endpoints (API_SPEC §7). POST streams a turn; GET loads history.

The POST does the prepare step first (ownership 404 / duplicate 409 as normal JSON), then
returns an SSE stream — so error status codes are set before the stream body starts.
"""

import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, SessionDep
from app.schemas.message import MessageList, MessageResponse, SendMessageRequest
from app.service import message_service
from app.sse import format_sse

router = APIRouter(prefix="/api/conversations/{conversation_id}/messages", tags=["messages"])


@router.post("")
async def send_message(
    conversation_id: uuid.UUID,
    body: SendMessageRequest,
    request: Request,
    current_user: CurrentUser,
    session: SessionDep,
) -> StreamingResponse:
    # Raises ConversationNotFoundError (404) or DuplicateMessageError (409) before streaming.
    prepared = await message_service.prepare_turn(
        session,
        conversation_id=conversation_id,
        user_id=current_user.id,
        content=body.content,
        client_message_id=body.client_message_id,
    )
    provider = request.app.state.llm_provider

    async def event_source():
        async for name, data in message_service.stream_turn(
            session, provider, prepared, is_disconnected=request.is_disconnected
        ):
            yield format_sse(name, data)

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.get("", response_model=MessageList)
async def list_messages(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> MessageList:
    items, next_cursor = await message_service.list_messages(
        session, conversation_id=conversation_id, user_id=current_user.id, limit=limit, cursor=cursor
    )
    return MessageList(
        items=[MessageResponse.model_validate(m) for m in items], next_cursor=next_cursor
    )
```

- [ ] **Step 6: Register the router**

In `app/main.py`, update the import and registration:

```python
from app.api.routes import chat, conversations, health, messages, profile
```

and after `app.include_router(conversations.router)` add:

```python
    app.include_router(messages.router)
```

- [ ] **Step 7: Run the endpoint tests**

Run: `cd backend && uv run pytest tests/test_messages_api.py -v`
Expected: PASS (5 tests).

- [ ] **Step 8: Run the full backend suite (no regressions)**

Run: `cd backend && uv run pytest -q && uv run ruff check .`
Expected: all pass, lint clean.

- [ ] **Step 9: Commit**

```bash
git add backend/app/schemas/message.py backend/app/api/routes/messages.py backend/app/main.py backend/app/service/message_service.py backend/tests/test_messages_api.py
git commit -m "feat(api): POST (stream) and GET (history) conversation messages"
```

---

## Task 8: Frontend — rework the stream client

**Files:**
- Modify: `frontend/lib/chat-stream.ts`

**Interfaces:**
- Produces: `streamMessage(conversationId: string, content: string, clientMessageId: string, signal: AbortSignal) -> AsyncGenerator<ChatEvent>` where `ChatEvent` gains a `start` variant `{ user_message_id, assistant_message_id }` and `done` carries `{ assistant_message_id, status }`. Attaches the Supabase token.

- [ ] **Step 1: Rewrite the stream client**

Replace `frontend/lib/chat-stream.ts` with:

```ts
// Streams a persisted chat turn from POST /api/conversations/{id}/messages.
// fetch + ReadableStream (not EventSource) so we can POST, send the Authorization header,
// and a client_message_id body (ADR-0001). Frame parsing is unchanged from Epic 1.
import { createClient } from "@/lib/supabase/client";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export interface ChatMetadata {
  provider: string;
  model: string | null;
  time_to_first_token_ms: number;
  total_latency_ms: number;
  tokens_generated: number;
  tokens_per_second: number;
}

export type ChatEvent =
  | { event: "start"; data: { user_message_id: string; assistant_message_id: string } }
  | { event: "token"; data: { content: string } }
  | { event: "metadata"; data: ChatMetadata }
  | { event: "done"; data: { assistant_message_id: string; status: string } }
  | { event: "error"; data: { code: string; message: string } };

function parseFrame(frame: string): ChatEvent | null {
  let event = "";
  let data = "";
  for (const line of frame.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data = line.slice(6);
  }
  if (!event) return null;
  return { event, data: JSON.parse(data) } as ChatEvent;
}

export async function* streamMessage(
  conversationId: string,
  content: string,
  clientMessageId: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const {
    data: { session },
  } = await createClient().auth.getSession();

  const response = await fetch(`${API_BASE}/api/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(session?.access_token ? { Authorization: `Bearer ${session.access_token}` } : {}),
    },
    body: JSON.stringify({ content, client_message_id: clientMessageId }),
    signal,
  });

  if (response.status === 409) {
    // Duplicate submission — the turn already exists; caller should reload history.
    throw new Error("DUPLICATE");
  }
  if (!response.ok || !response.body) {
    throw new Error(`Stream request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (!frame.trim()) continue;
      const parsed = parseFrame(frame);
      if (parsed) yield parsed;
    }
  }
}
```

- [ ] **Step 2: Verify the frontend still type-checks / builds**

Run:
```bash
cd frontend && NEXT_PUBLIC_SUPABASE_URL=https://placeholder.supabase.co \
  NEXT_PUBLIC_SUPABASE_ANON_KEY=placeholder NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 pnpm build
```
Expected: Compiles (the old `use-chat-stream.ts` still imports `streamChat`; if the build fails on that, it is replaced in Task 10 — acceptable to build after Task 10). If you implement tasks in order, run the build at Task 10 instead.

- [ ] **Step 3: Commit**

```bash
git add frontend/lib/chat-stream.ts
git commit -m "feat(frontend): stream client posts to persisted message endpoint with auth"
```

---

## Task 9: Frontend — conversation and message hooks

**Files:**
- Create: `frontend/hooks/use-conversations.ts`
- Create: `frontend/hooks/use-messages.ts`

**Interfaces:**
- Consumes: `apiFetch` (`frontend/lib/api.ts`), `Conversation` (`frontend/lib/schemas.ts`).
- Produces:
  - `useConversations()` → TanStack query for `Conversation[]` + `createConversation()` + `deleteConversation(id)` mutations.
  - `useMessages(conversationId | null)` → query returning `MessageDTO[]`.

- [ ] **Step 1: Add the message DTO type**

Append to `frontend/lib/schemas.ts`:

```ts
export interface MessageDTO {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  status: string;
  tokens_per_second: number | null;
  time_to_first_token_ms: number | null;
  model_provider: string | null;
  created_at: string;
}
```

- [ ] **Step 2: Write `use-conversations.ts`**

Create `frontend/hooks/use-conversations.ts`:

```ts
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";
import type { Conversation } from "@/lib/schemas";

interface ConversationList {
  items: Conversation[];
  next_cursor: string | null;
}

export function useConversations() {
  const queryClient = useQueryClient();

  const list = useQuery({
    queryKey: ["conversations"],
    queryFn: () => apiFetch<ConversationList>("/api/conversations"),
  });

  const create = useMutation({
    mutationFn: () =>
      apiFetch<Conversation>("/api/conversations", {
        method: "POST",
        body: JSON.stringify({ title: null }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["conversations"] }),
  });

  const remove = useMutation({
    mutationFn: (id: string) => apiFetch<void>(`/api/conversations/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["conversations"] }),
  });

  return {
    conversations: list.data?.items ?? [],
    isLoading: list.isLoading,
    createConversation: create.mutateAsync,
    deleteConversation: remove.mutateAsync,
  };
}
```

- [ ] **Step 3: Write `use-messages.ts`**

Create `frontend/hooks/use-messages.ts`:

```ts
"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";
import type { MessageDTO } from "@/lib/schemas";

interface MessageList {
  items: MessageDTO[];
  next_cursor: string | null;
}

export function useMessages(conversationId: string | null) {
  return useQuery({
    queryKey: ["messages", conversationId],
    enabled: conversationId !== null,
    queryFn: () =>
      apiFetch<MessageList>(`/api/conversations/${conversationId}/messages`),
  });
}
```

- [ ] **Step 4: Commit**

```bash
git add frontend/lib/schemas.ts frontend/hooks/use-conversations.ts frontend/hooks/use-messages.ts
git commit -m "feat(frontend): conversation and message query hooks"
```

---

## Task 10: Frontend — sidebar + conversation-bound chat

**Files:**
- Rewrite: `frontend/components/chat.tsx`
- Delete: `frontend/hooks/use-chat-stream.ts` (replaced by inline logic bound to a conversation)

**Interfaces:**
- Consumes: `useConversations`, `useMessages`, `streamMessage`, `createClient` (sign out), TanStack `useQueryClient`.

- [ ] **Step 1: Rewrite `components/chat.tsx`**

Replace `frontend/components/chat.tsx` with:

```tsx
"use client";

// Conversation-bound chat: a sidebar lists the user's conversations; the main pane shows
// the selected conversation's history (loaded from the backend) and streams new turns into
// it. Streaming logic is bound to a conversation id and attaches a client_message_id.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useConversations } from "@/hooks/use-conversations";
import { useMessages } from "@/hooks/use-messages";
import { type ChatMetadata, streamMessage } from "@/lib/chat-stream";
import type { MessageDTO } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/client";

interface UIMessage {
  role: "user" | "assistant";
  content: string;
  metadata?: ChatMetadata;
  error?: string;
}

function uuid(): string {
  return crypto.randomUUID();
}

export function Chat() {
  const queryClient = useQueryClient();
  const { conversations, createConversation, deleteConversation } = useConversations();
  const [activeId, setActiveId] = useState<string | null>(null);
  const { data: history } = useMessages(activeId);

  const [live, setLive] = useState<UIMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Show persisted history for the active conversation; live overlays it while streaming.
  const messages: UIMessage[] = live.length
    ? live
    : (history?.items ?? []).map((m: MessageDTO) => ({
        role: m.role === "user" ? "user" : "assistant",
        content: m.content,
      }));

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages]);

  useEffect(() => {
    setLive([]); // reset overlay when switching conversations
  }, [activeId]);

  const newConversation = async () => {
    const conv = await createConversation();
    setActiveId(conv.id);
  };

  const send = async () => {
    const content = input.trim();
    if (!content || isStreaming || !activeId) return;
    setInput("");
    setIsStreaming(true);

    const base: UIMessage[] = [
      ...messages,
      { role: "user", content },
      { role: "assistant", content: "" },
    ];
    setLive(base);
    const patchLast = (patch: (m: UIMessage) => UIMessage) =>
      setLive((prev) => {
        const next = [...prev];
        next[next.length - 1] = patch(next[next.length - 1]);
        return next;
      });

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      for await (const ev of streamMessage(activeId, content, uuid(), controller.signal)) {
        if (ev.event === "token") {
          patchLast((m) => ({ ...m, content: m.content + ev.data.content }));
        } else if (ev.event === "metadata") {
          patchLast((m) => ({ ...m, metadata: ev.data }));
        } else if (ev.event === "error") {
          patchLast((m) => ({ ...m, error: ev.data.message }));
        }
      }
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        patchLast((m) => ({ ...m, error: "連線中斷，請重試。" }));
      }
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
      // Persisted history is now authoritative; refresh it and the sidebar (auto-title).
      await queryClient.invalidateQueries({ queryKey: ["messages", activeId] });
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setLive([]);
    }
  };

  const signOut = async () => {
    await createClient().auth.signOut();
    window.location.href = "/login";
  };

  return (
    <div className="mx-auto flex h-dvh w-full max-w-5xl">
      {/* Sidebar */}
      <aside className="flex w-64 flex-col border-r border-black/10 dark:border-white/10">
        <button onClick={newConversation} className="m-3 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white">
          + 新對話
        </button>
        <div className="flex-1 overflow-y-auto px-2">
          {conversations.map((c) => (
            <div key={c.id} className="group flex items-center">
              <button
                onClick={() => setActiveId(c.id)}
                className={`flex-1 truncate rounded px-2 py-2 text-left text-sm ${
                  c.id === activeId ? "bg-black/10 dark:bg-white/15" : "hover:bg-black/5 dark:hover:bg-white/10"
                }`}
              >
                {c.title}
              </button>
              <button
                onClick={async () => {
                  await deleteConversation(c.id);
                  if (activeId === c.id) setActiveId(null);
                }}
                className="px-2 text-black/30 opacity-0 group-hover:opacity-100 dark:text-white/30"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
        <button onClick={signOut} className="m-3 text-left text-sm text-black/50 dark:text-white/50">
          登出
        </button>
      </aside>

      {/* Main pane */}
      <main className="flex flex-1 flex-col">
        <header className="border-b border-black/10 px-4 py-3 dark:border-white/10">
          <h1 className="text-lg font-semibold">FinMentor</h1>
          <p className="text-xs text-black/50 dark:text-white/50">個人 AI 財經導師</p>
        </header>

        <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-6">
          {!activeId && (
            <p className="mt-20 text-center text-sm text-black/40 dark:text-white/40">
              選擇左側對話，或按「+ 新對話」開始。
            </p>
          )}
          {messages.map((message, i) => (
            <div key={i} className={message.role === "user" ? "flex justify-end" : "flex justify-start"}>
              <div className={message.role === "user"
                ? "max-w-[85%] rounded-2xl bg-blue-600 px-4 py-2 text-white"
                : "max-w-[85%] rounded-2xl bg-black/5 px-4 py-2 dark:bg-white/10"}>
                <p className="whitespace-pre-wrap break-words">
                  {message.content}
                  {message.role === "assistant" && isStreaming && i === messages.length - 1 && !message.error && (
                    <span className="animate-pulse">▋</span>
                  )}
                </p>
                {message.error && <p className="mt-1 text-sm text-red-500">{message.error}</p>}
                {message.metadata && (
                  <p className="mt-1 text-[11px] text-black/40 dark:text-white/40">
                    {message.metadata.tokens_per_second} tok/s · 首字 {message.metadata.time_to_first_token_ms}ms · {message.metadata.provider}
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
          className="border-t border-black/10 p-4 dark:border-white/10"
        >
          <div className="flex gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!activeId}
              placeholder={activeId ? "輸入你的問題…" : "先選擇或建立一個對話"}
              className="flex-1 rounded-full border border-black/15 bg-transparent px-4 py-2 outline-none focus:border-blue-500 disabled:opacity-50 dark:border-white/20"
            />
            {isStreaming ? (
              <button type="button" onClick={() => abortRef.current?.abort()} className="rounded-full bg-black/10 px-5 py-2 font-medium dark:bg-white/15">
                停止
              </button>
            ) : (
              <button type="submit" disabled={!input.trim() || !activeId} className="rounded-full bg-blue-600 px-5 py-2 font-medium text-white disabled:opacity-40">
                送出
              </button>
            )}
          </div>
        </form>
      </main>
    </div>
  );
}
```

- [ ] **Step 2: Delete the obsolete hook**

```bash
git rm frontend/hooks/use-chat-stream.ts
```

- [ ] **Step 3: Build and lint the frontend**

Run:
```bash
cd frontend && NEXT_PUBLIC_SUPABASE_URL=https://placeholder.supabase.co \
  NEXT_PUBLIC_SUPABASE_ANON_KEY=placeholder NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 pnpm build && pnpm lint
```
Expected: Compiles successfully; lint clean.

- [ ] **Step 4: Commit**

```bash
git add frontend/components/chat.tsx frontend/hooks/use-chat-stream.ts
git commit -m "feat(frontend): sidebar, conversation switching, and persisted chat turns"
```

---

## Task 11: Full verification and manual end-to-end

**Files:** none (verification only)

- [ ] **Step 1: Full backend suite + lint**

Run: `cd backend && uv run pytest -v && uv run ruff check .`
Expected: all pass (Epic 1/2/3), lint clean. Show the output.

- [ ] **Step 2: Manual end-to-end over a live server**

Start the stack (`./scripts/dev-up.sh`), then with a FakeVerifier token (as in the Epic 2 manual check) confirm, against `http://localhost:8000`:
- `POST /api/conversations` → 201, note the id.
- `POST /api/conversations/{id}/messages` with `{content, client_message_id}` → streams `start`/`token`/`metadata`/`done`.
- `GET /api/conversations/{id}/messages` → returns the user + assistant messages, assistant `status:"completed"`.
- Repeat the same `client_message_id` → `409` with `code:"DUPLICATE_MESSAGE"` and `details.user_message_id`.
- `GET /api/conversations` → the conversation's title is now the first message text.
- A second user's token cannot POST or GET on this conversation → `404`.

- [ ] **Step 3: Clean up manual rows**

Run: `docker exec finmentor-db psql -U finmentor -d finmentor -q -c "TRUNCATE users, learning_profiles, conversations, messages RESTART IDENTITY CASCADE;"`

- [ ] **Step 4: Final commit if any docs/notes changed** (otherwise skip)

---

## Self-Review

**Spec coverage** (against `docs/superpowers/specs/2026-08-10-epic-3-chat-persistence-design.md`):
- §3 endpoint + lifecycle → Tasks 5, 6, 7.
- §3.3 user-message-first, assistant placeholder, single finalize → Tasks 5, 6.
- §4 idempotency (insert-and-catch, 409 + ids, no replay) → Tasks 3, 5, 7.
- §5 cancel/fail preserve partial, user message intact → Task 6.
- §6 history load, ownership, retrieval_sources returned → Tasks 3, 7 (column returned via `MessageResponse`).
- §7 frontend sidebar/switch/send/auto-title → Tasks 8, 9, 10.
- §8 test-first list → each backend task leads with its test; UI not test-first.

**Placeholder scan:** none — every step has concrete code/commands.

**Type consistency:** `PreparedTurn(user_message_id, assistant_message_id, content)` defined in Task 5, used in Task 6/7; `stream_turn(..., is_disconnected=)` signature consistent across Tasks 6/7; `streamMessage(conversationId, content, clientMessageId, signal)` consistent across Tasks 8/10; `finalize_assistant` kwargs consistent between Tasks 3 and 6.

**Deferred (LATER, per spec §2):** real LLM (Epic 4), retrieval/citation content (Epic 5), topic_id/progress, regenerate, concurrency queue — no tasks, by design.
