# Epic 4 — Real LLM (OpenAI-compatible provider, local Ollama) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Swap MockProvider for a real open-weight LLM served over an OpenAI-compatible endpoint (local Ollama for stage 1), with a mentor system prompt + safety guardrails, personalization, multi-turn history, and OpenCC Traditional-Chinese output — while business code stays put.

**Architecture:** A new `OpenAICompatibleProvider` (httpx streaming) implements the existing `LLMProvider` interface, so `stream_turn`/persistence are unchanged in shape. Prompt assembly (system + profile + recent history + current question) moves into `service/prompt.py`, fed by DB data in `prepare_turn`. OpenCC converts each streamed chunk inside the provider. The same provider serves Ollama / vLLM / hosted by config (`LLM_BASE_URL`); only Ollama is validated now.

**Tech Stack:** FastAPI, SQLAlchemy async, httpx (streaming), OpenCC, pytest (httpx MockTransport for deterministic provider tests); Ollama on the host for manual e2e.

## Global Constraints

- **Business logic never in route handlers**; LLM access only via the provider abstraction — no vendor SDK. The endpoint reads `request.app.state.llm_provider` (unchanged).
- **The real model NEVER enters automated tests.** Provider tests use `httpx.MockTransport` with canned SSE; no Ollama/network in the test path (CLAUDE.md).
- **User-facing model output is Traditional Chinese** — every real-model chunk passes through OpenCC `s2twp` before it is yielded/persisted (ADR-0008).
- **Safety**: the system prompt must refuse individual buy/sell/timing advice and redirect to the concept (design §10). A UI disclaimer is shown.
- **Provider selection is config, not code** (ADR-0005): `LLM_PROVIDER` switches mock ↔ openai_compatible; `LLM_BASE_URL` switches Ollama ↔ vLLM ↔ hosted.
- **Python** via `uv` (`uv run`, `uv add`); line length 100; ruff `E,F,I,UP,B`. **JS** via `pnpm`.
- **No AI attribution** anywhere (CLAUDE.md).
- Test DB is Docker Postgres `finmentor_test`; reuse `tests/conftest.py`, `tests/factories.py`.

## File Structure

**Backend**
- Modify `app/config.py` — add `llm_api_key`, `llm_timeout_s`.
- Create `app/providers/errors.py` — `ProviderError` / `LLMUnavailableError` / `LLMTimeoutError` (each carries `.code`).
- Create `app/providers/textproc.py` — `to_traditional(text)` via OpenCC `s2twp` (module singleton).
- Create `app/providers/openai_compatible.py` — `OpenAICompatibleProvider` (httpx streaming + OpenCC + error mapping + health_check).
- Modify `app/providers/factory.py` — build `OpenAICompatibleProvider` for `"openai_compatible"`.
- Create `app/service/prompt.py` — `SYSTEM_PROMPT` + `build_messages(profile, history, current_content)` (pure).
- Modify `app/repository/message_repo.py` — add `recent_by_conversation`.
- Modify `app/service/message_service.py` — `prepare_turn` loads profile + history and builds `PreparedTurn.llm_messages`; `stream_turn` uses it + classifies errors.
- Modify `app/main.py`? No — provider already on `app.state`; factory change is enough.
- Tests: `tests/test_textproc.py`, `tests/test_openai_provider.py`, `tests/test_prompt.py`, `tests/test_message_repo.py` (add), `tests/test_message_service.py` (add), `tests/test_auth_verifier.py`? no. Factory test in `tests/test_llm_factory.py`.

**Frontend**
- Modify `frontend/components/chat.tsx` — add the disclaimer line.

**Ops (manual, with the user)**
- Install Ollama, `ollama pull <small Qwen>`, set `.env`, manual e2e.

---

## Task 1: Config + provider error types + OpenCC dependency

**Files:**
- Modify: `app/config.py`
- Create: `app/providers/errors.py`
- Modify: `backend/pyproject.toml` (via `uv add`)

**Interfaces:**
- Produces: `Settings.llm_api_key: str | None`, `Settings.llm_timeout_s: float`; `ProviderError(Exception)` with class attr `code: str`; `LLMUnavailableError` (`code="LLM_UNAVAILABLE"`), `LLMTimeoutError` (`code="LLM_TIMEOUT"`).

- [ ] **Step 1: Add the OpenCC dependency**

Run: `cd backend && uv add opencc`
Expected: resolves and installs. If the `opencc` wheel fails to build on this machine, instead run `uv add opencc-python-reimplemented` and note the import name difference for Task 2. Verify import:
`uv run python -c "import opencc; print(opencc.OpenCC('s2twp').convert('风险'))"` → prints `風險`.

- [ ] **Step 2: Add config fields**

In `app/config.py`, after the existing `llm_model` field, add:

```python
    llm_api_key: str | None = None
    # Generous default: the M4's prefill is slow, so first-token latency can be tens of
    # seconds; too short a timeout would kill legitimate slow responses (design §4.4/§7).
    llm_timeout_s: float = 120.0
```

- [ ] **Step 3: Create the provider error types**

Create `app/providers/errors.py`:

```python
"""Provider-layer errors. stream_turn maps these to SSE error codes (API_SPEC §3)."""


class ProviderError(Exception):
    """Base for expected provider failures. `code` becomes the SSE error event's code."""

    code = "INTERNAL_ERROR"


class LLMUnavailableError(ProviderError):
    code = "LLM_UNAVAILABLE"


class LLMTimeoutError(ProviderError):
    code = "LLM_TIMEOUT"
```

- [ ] **Step 4: Verify imports**

Run: `cd backend && uv run python -c "from app.providers.errors import LLMTimeoutError; from app.config import Settings; print(LLMTimeoutError().code, Settings().llm_timeout_s)"`
Expected: `LLM_TIMEOUT 120.0`

- [ ] **Step 5: Commit**

```bash
git add backend/app/config.py backend/app/providers/errors.py backend/pyproject.toml backend/uv.lock
git commit -m "feat(llm): add OpenCC dep, LLM timeout/api-key config, provider error types"
```

---

## Task 2: OpenCC Traditional-Chinese converter

**Files:**
- Create: `app/providers/textproc.py`
- Test: `tests/test_textproc.py`

**Interfaces:**
- Produces: `to_traditional(text: str) -> str` — converts Simplified → Traditional (Taiwan) via OpenCC `s2twp`; safe/lossless on already-Traditional text.

- [ ] **Step 1: Write the failing test**

Create `tests/test_textproc.py`:

```python
"""OpenCC conversion guarantees Traditional-Chinese output (ADR-0008)."""

from app.providers.textproc import to_traditional


def test_converts_simplified_to_traditional():
    assert to_traditional("投资风险") == "投資風險"


def test_traditional_is_unchanged():
    assert to_traditional("投資風險") == "投資風險"


def test_empty_string():
    assert to_traditional("") == ""
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_textproc.py -v`
Expected: FAIL (module missing).

- [ ] **Step 3: Write the implementation**

Create `app/providers/textproc.py`:

```python
"""Traditional-Chinese post-processing (ADR-0008).

Real Qwen output drifts into Simplified mid-response and the system prompt cannot fully
suppress it, so every model chunk is converted with OpenCC s2twp (Simplified -> Traditional
incl. Taiwanese phrasing). Conversion is deterministic, lossless on already-Traditional
text, and fast (table lookup), so applying it per-chunk does not break streaming.
"""

import opencc

_converter = opencc.OpenCC("s2twp")


def to_traditional(text: str) -> str:
    return _converter.convert(text)
```

(If Step-1 of Task 1 required `opencc-python-reimplemented`, use `OpenCC("s2twp.json")` instead.)

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_textproc.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/providers/textproc.py backend/tests/test_textproc.py
git commit -m "feat(llm): OpenCC s2twp converter for guaranteed Traditional-Chinese output"
```

---

## Task 3: OpenAICompatibleProvider

**Files:**
- Create: `app/providers/openai_compatible.py`
- Test: `tests/test_openai_provider.py`

**Interfaces:**
- Consumes: `LLMProvider`/`ChatMessage` (`app/providers/base.py`), `to_traditional` (Task 2), `LLMUnavailableError`/`LLMTimeoutError` (Task 1).
- Produces: `OpenAICompatibleProvider(base_url, model, api_key=None, timeout_s=120.0)` with `name="openai_compatible"`, async `stream_chat(messages, *, model=None)` yielding Traditional-Chinese text chunks, and async `health_check()`. Accepts an optional `client` (httpx.AsyncClient) for test injection.

- [ ] **Step 1: Write the failing test**

Create `tests/test_openai_provider.py`:

```python
"""OpenAICompatibleProvider parses OpenAI-compatible SSE, converts to Traditional, and
maps transport failures to typed provider errors — all against a fake endpoint."""

import httpx
import pytest

from app.providers.base import ChatMessage
from app.providers.errors import LLMTimeoutError, LLMUnavailableError
from app.providers.openai_compatible import OpenAICompatibleProvider

_SSE = (
    'data: {"choices":[{"delta":{"content":"投资"}}]}\n\n'
    'data: {"choices":[{"delta":{"content":"风险"}}]}\n\n'
    "data: [DONE]\n\n"
)


def _provider(handler) -> OpenAICompatibleProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test/v1")
    return OpenAICompatibleProvider(
        base_url="http://test/v1", model="test-model", client=client
    )


async def test_streams_and_converts_to_traditional():
    provider = _provider(lambda req: httpx.Response(200, text=_SSE))
    chunks = [c async for c in provider.stream_chat([ChatMessage(role="user", content="hi")])]
    assert chunks == ["投資", "風險"]  # simplified in, traditional out


async def test_connect_error_maps_to_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused")

    provider = _provider(handler)
    with pytest.raises(LLMUnavailableError):
        [c async for c in provider.stream_chat([ChatMessage(role="user", content="hi")])]


async def test_timeout_maps_to_timeout_error():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    provider = _provider(handler)
    with pytest.raises(LLMTimeoutError):
        [c async for c in provider.stream_chat([ChatMessage(role="user", content="hi")])]


async def test_health_check_true_when_endpoint_ok():
    provider = _provider(lambda req: httpx.Response(200, json={"data": []}))
    assert await provider.health_check() is True


async def test_health_check_false_when_endpoint_down():
    def handler(req):
        raise httpx.ConnectError("refused")

    provider = _provider(handler)
    assert await provider.health_check() is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_openai_provider.py -v`
Expected: FAIL (module missing).

- [ ] **Step 3: Write the implementation**

Create `app/providers/openai_compatible.py`:

```python
"""Real LLM over an OpenAI-compatible endpoint (Ollama / vLLM / hosted; ADR-0005).

Speaks POST /chat/completions with stream=true, parses the SSE deltas, and yields each
through OpenCC so output is Traditional Chinese. One class serves all three stages — they
differ only by base_url/api_key (config), not code. Transport failures become typed
provider errors so stream_turn can emit the right SSE code.
"""

import json
from collections.abc import AsyncIterator

import httpx

from app.providers.base import ChatMessage, LLMProvider
from app.providers.errors import LLMTimeoutError, LLMUnavailableError
from app.providers.textproc import to_traditional


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_s: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._model = model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = client or httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=timeout_s
        )

    @property
    def name(self) -> str:
        return "openai_compatible"

    async def stream_chat(
        self, messages: list[ChatMessage], *, model: str | None = None
    ) -> AsyncIterator[str]:
        payload = {
            "model": model or self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
        }
        try:
            async with self._client.stream("POST", "/chat/completions", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line.removeprefix("data: ").strip()
                    if data == "[DONE]":
                        break
                    delta = json.loads(data)["choices"][0]["delta"].get("content")
                    if delta:
                        yield to_traditional(delta)  # Traditional-Chinese guarantee (ADR-0008)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("The model took too long to respond.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError("The model endpoint is unavailable.") from exc

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get("/models")
            return resp.status_code == 200
        except httpx.HTTPError:
            return False
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_openai_provider.py -v`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/providers/openai_compatible.py backend/tests/test_openai_provider.py
git commit -m "feat(llm): OpenAICompatibleProvider — streaming, OpenCC, typed errors, health check"
```

---

## Task 4: Factory wiring

**Files:**
- Modify: `app/providers/factory.py`
- Test: `tests/test_llm_factory.py`

**Interfaces:**
- Consumes: `Settings`, `OpenAICompatibleProvider`.
- Produces: `build_llm_provider(settings)` returns an `OpenAICompatibleProvider` when `llm_provider == "openai_compatible"`; raises `ValueError` if `llm_base_url` or `llm_model` is missing.

- [ ] **Step 1: Write the failing test**

Create `tests/test_llm_factory.py`:

```python
"""build_llm_provider selects the provider from settings (ADR-0005)."""

import pytest

from app.config import Settings
from app.providers.factory import build_llm_provider
from app.providers.mock import MockProvider
from app.providers.openai_compatible import OpenAICompatibleProvider


def test_builds_mock():
    assert isinstance(build_llm_provider(Settings(llm_provider="mock")), MockProvider)


def test_builds_openai_compatible():
    p = build_llm_provider(
        Settings(
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen3:4b",
        )
    )
    assert isinstance(p, OpenAICompatibleProvider)


def test_openai_compatible_requires_base_url_and_model():
    with pytest.raises(ValueError):
        build_llm_provider(Settings(llm_provider="openai_compatible", llm_base_url=None))
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_llm_factory.py -v`
Expected: FAIL (NotImplementedError / wrong branch).

- [ ] **Step 3: Write the implementation**

In `app/providers/factory.py`, replace the `openai_compatible` branch:

```python
    if settings.llm_provider == "openai_compatible":
        if not settings.llm_base_url or not settings.llm_model:
            raise ValueError(
                "LLM_BASE_URL and LLM_MODEL are required when LLM_PROVIDER=openai_compatible."
            )
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            timeout_s=settings.llm_timeout_s,
        )
```

and add the import at the top:

```python
from .openai_compatible import OpenAICompatibleProvider
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_llm_factory.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/providers/factory.py backend/tests/test_llm_factory.py
git commit -m "feat(llm): wire OpenAICompatibleProvider into the provider factory"
```

---

## Task 5: Prompt assembly (system prompt + personalization + history)

**Files:**
- Create: `app/service/prompt.py`
- Test: `tests/test_prompt.py`

**Interfaces:**
- Consumes: `ChatMessage` (`app/providers/base.py`); a profile object with `.experience_level/.learning_goal/.preferred_style` (or `None`); a list of message-like objects with `.role/.content`.
- Produces: `SYSTEM_PROMPT: str`; `build_messages(profile, history, current_content) -> list[ChatMessage]` → `[system(+profile)] + [user/assistant history] + [user current]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_prompt.py`:

```python
"""Prompt assembly: system + profile personalization + recent history + current question."""

from dataclasses import dataclass

from app.service.prompt import build_messages


@dataclass
class _Profile:
    experience_level: str
    learning_goal: str
    preferred_style: str


@dataclass
class _Msg:
    role: str
    content: str


def test_shape_system_history_current():
    history = [_Msg("user", "什麼是 ETF?"), _Msg("assistant", "ETF 是...")]
    msgs = build_messages(None, history, "那它跟股票差在哪?")
    assert msgs[0].role == "system"
    assert [m.role for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[-1].content == "那它跟股票差在哪?"


def test_profile_is_injected_into_system_prompt():
    profile = _Profile("beginner", "investment_basics", "real_life_examples")
    msgs = build_messages(profile, [], "什麼是複利?")
    assert "beginner" in msgs[0].content
    assert "investment_basics" in msgs[0].content


def test_no_profile_still_valid():
    msgs = build_messages(None, [], "什麼是複利?")
    assert msgs[0].role == "system"
    assert msgs[-1].content == "什麼是複利?"
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_prompt.py -v`
Expected: FAIL (module missing).

- [ ] **Step 3: Write the implementation**

Create `app/service/prompt.py`:

```python
"""Builds the message list sent to the model: system prompt (persona + safety guardrails,
design §10) + the student's profile (personalization) + recent history (multi-turn) + the
current question. Pure — the DB loading lives in prepare_turn. The model is stateless, so
this whole list is re-sent every turn."""

from app.providers.base import ChatMessage

SYSTEM_PROMPT = (
    "你是 FinMentor,一位個人理財課程的 AI 財經學習導師。\n"
    "【目標】用繁體中文、台灣用語,幫助學生「理解」理財與投資的概念。"
    "採問答引導式教學:先解釋概念,再舉生活化的例子。\n"
    "【範圍與界線】你教的是「概念」,不是投資建議。你不是理財顧問,"
    "不推薦個股、不預測漲跌、不提供買賣或進出場時機。\n"
    "【安全規則】(重要)當使用者問「我該不該買 X」「現在能不能進場」「X 會漲嗎」這類"
    "個別買賣或時機問題:禮貌婉拒,說明你只能教觀念、不能給個人化投資建議,"
    "並把話題導回背後的相關概念(例如風險分散、資產配置、複利)。\n"
    "【風格】依學生的程度調整深淺;beginner 用更白話、少術語。"
)


def build_messages(profile, history, current_content: str) -> list[ChatMessage]:
    system = SYSTEM_PROMPT
    if profile is not None:
        system += (
            f"\n【這位學生】經驗={profile.experience_level}、"
            f"目標={profile.learning_goal}、偏好={profile.preferred_style}。"
            "請據此調整深淺與舉例。"
        )
    messages = [ChatMessage(role="system", content=system)]
    for m in history:
        if m.role in ("user", "assistant") and m.content:
            messages.append(ChatMessage(role=m.role, content=m.content))
    messages.append(ChatMessage(role="user", content=current_content))
    return messages
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_prompt.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/service/prompt.py backend/tests/test_prompt.py
git commit -m "feat(llm): prompt assembly with mentor system prompt, profile, and history"
```

---

## Task 6: Recent-history repository query

**Files:**
- Modify: `app/repository/message_repo.py`
- Test: `tests/test_message_repo.py` (add a case)

**Interfaces:**
- Produces: `recent_by_conversation(session, *, conversation_id, limit) -> list[Message]` — the most recent `limit` messages, returned oldest-first.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_message_repo.py`:

```python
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_message_repo.py -k recent -v`
Expected: FAIL (`recent_by_conversation` missing).

- [ ] **Step 3: Write the implementation**

Append to `app/repository/message_repo.py`:

```python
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
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd backend && uv run pytest tests/test_message_repo.py -v`
Expected: PASS (all, incl. the new case).

- [ ] **Step 5: Commit**

```bash
git add backend/app/repository/message_repo.py backend/tests/test_message_repo.py
git commit -m "feat(messages): recent_by_conversation for prompt history"
```

---

## Task 7: prepare_turn builds the LLM message list

**Files:**
- Modify: `app/service/message_service.py`
- Test: `tests/test_message_service.py` (add a case)

**Interfaces:**
- Consumes: `profile_repo.get`, `message_repo.recent_by_conversation`, `prompt.build_messages`.
- Produces: `PreparedTurn` gains `llm_messages: list[ChatMessage]`; `prepare_turn` loads the profile and the recent history (BEFORE inserting the new user message) and stores the assembled `llm_messages`.

**Constant:** `HISTORY_LIMIT = 6` (design D10).

- [ ] **Step 1: Write the failing test**

Append to `tests/test_message_service.py`:

```python
from app.db.models.learning_profile import LearningProfile  # noqa: E402


async def test_prepare_turn_builds_llm_messages_with_profile_and_history():
    uid, conv_id = await _user_and_conversation()
    # a profile + one prior turn
    async with async_session() as s:
        s.add(
            LearningProfile(
                user_id=uid, experience_level="beginner",
                learning_goal="investment_basics", preferred_style="real_life_examples",
            )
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
    assert "beginner" in prepared.llm_messages[0].content   # personalization
    assert prepared.llm_messages[-1].content == "第二題"     # current question
    assert any(m.content == "第一題" for m in prepared.llm_messages)  # history included
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_message_service.py -k builds_llm_messages -v`
Expected: FAIL (`llm_messages` missing).

- [ ] **Step 3: Write the implementation**

In `app/service/message_service.py`:

Add imports:
```python
from app.providers.base import ChatMessage
from app.repository import conversation_repo, message_repo, profile_repo
from app.service import prompt
```
(merge with existing `from app.repository import conversation_repo, message_repo`).

Add the constant near `TITLE_MAX_LEN`:
```python
HISTORY_LIMIT = 6
```

Add `llm_messages` to `PreparedTurn`:
```python
@dataclass
class PreparedTurn:
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    content: str
    llm_messages: list[ChatMessage]
```

In `prepare_turn`, after the ownership check and BEFORE inserting the user message, load profile + history:
```python
    profile = await profile_repo.get(session, user_id)
    history = await message_repo.recent_by_conversation(
        session, conversation_id=conversation_id, limit=HISTORY_LIMIT
    )
```

And change the final `return` to include the assembled messages:
```python
    return PreparedTurn(
        user_message_id=user_message.id,
        assistant_message_id=assistant_placeholder.id,
        content=content,
        llm_messages=prompt.build_messages(profile, history, content),
    )
```

- [ ] **Step 4: Run the message_service tests**

Run: `cd backend && uv run pytest tests/test_message_service.py -v`
Expected: PASS (existing + the new case). The existing stream tests still pass because MockProvider ignores messages and prepare_turn now also returns llm_messages.

- [ ] **Step 5: Commit**

```bash
git add backend/app/service/message_service.py backend/tests/test_message_service.py
git commit -m "feat(chat): prepare_turn assembles the LLM prompt (system + profile + history)"
```

---

## Task 8: stream_turn uses llm_messages and classifies LLM errors

**Files:**
- Modify: `app/service/message_service.py`
- Test: `tests/test_message_service.py` (add a case)

**Interfaces:**
- Consumes: `ProviderError` (`app/providers/errors.py`), `PreparedTurn.llm_messages`.
- Produces: `stream_turn` sends `prepared.llm_messages` to the provider and, on a `ProviderError`, emits an SSE `error` with that error's `.code` (e.g. `LLM_TIMEOUT`); other exceptions stay `INTERNAL_ERROR`. Failed/cancelled behaviour (partial text preserved, user message intact) is unchanged.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_message_service.py`:

```python
from app.providers.errors import LLMTimeoutError  # noqa: E402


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
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && uv run pytest tests/test_message_service.py -k llm_timeout -v`
Expected: FAIL (code is `INTERNAL_ERROR`, not `LLM_TIMEOUT`).

- [ ] **Step 3: Write the implementation**

In `app/service/message_service.py`, add the import:
```python
from app.providers.errors import ProviderError
```

In `stream_turn`, change the provider call to use the assembled messages:
```python
        async for chunk in provider.stream_chat(prepared.llm_messages, model=model):
```
(replace the old `[ChatMessage(role="user", content=prepared.content)]`).

Replace the single `except Exception` block with typed handling, tracking the code:
```python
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
        status = "failed"
        error_code = exc.code
    except Exception:
        status = "failed"
```

And in the failed branch, use the code + a friendly message:
```python
    if status == "failed":
        messages_by_code = {
            "LLM_UNAVAILABLE": "模型暫時無法使用,請稍後再試。",
            "LLM_TIMEOUT": "模型回應逾時,請重試。",
        }
        yield "error", {
            "code": error_code,
            "message": messages_by_code.get(error_code, "The model failed to respond."),
        }
        return
```

If `ChatMessage` is no longer referenced in this file after the change, remove its now-unused import.

- [ ] **Step 4: Run the full message_service suite**

Run: `cd backend && uv run pytest tests/test_message_service.py -v`
Expected: PASS (existing completed/cancelled/failed + the new LLM_TIMEOUT case).

- [ ] **Step 5: Full backend suite + lint**

Run: `cd backend && uv run pytest -q && uv run ruff check .`
Expected: all pass; lint clean.

- [ ] **Step 6: Commit**

```bash
git add backend/app/service/message_service.py backend/tests/test_message_service.py
git commit -m "feat(chat): stream real prompt and map provider errors to LLM_UNAVAILABLE/LLM_TIMEOUT"
```

---

## Task 9: Frontend disclaimer

**Files:**
- Modify: `frontend/components/chat.tsx`

- [ ] **Step 1: Add the disclaimer above the input form**

In `frontend/components/chat.tsx`, inside the `<form>` (or directly above it in the main pane), add a small line:

```tsx
        <p className="px-4 pb-2 text-center text-[11px] text-black/40 dark:text-white/40">
          FinMentor 提供的是理財觀念教學，非投資建議。
        </p>
```

Place it just before the `<div className="flex gap-2">` inside the form so it sits above the input.

- [ ] **Step 2: Build and lint**

Run:
```bash
cd frontend && NEXT_PUBLIC_SUPABASE_URL=https://placeholder.supabase.co \
  NEXT_PUBLIC_SUPABASE_ANON_KEY=placeholder NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 pnpm build && pnpm lint
```
Expected: compiles; lint clean.

- [ ] **Step 3: Commit**

```bash
git add frontend/components/chat.tsx
git commit -m "feat(ui): add non-advice disclaimer to the chat view"
```

---

## Task 10: Ollama setup, manual end-to-end, `.env.example` update

**Files:**
- Modify: `.env.example` (document the LLM vars)
- Ops: install Ollama + pull a model (with the user)

- [ ] **Step 1: Document the LLM env vars**

In `.env.example`, update the LLM section to:

```
# --- LLM provider (ADR-0005) ---
# mock = deterministic in-process (dev/tests, no model). openai_compatible = real model over
# an OpenAI-compatible endpoint (Ollama / vLLM / hosted) — switch stages by changing base_url.
LLM_PROVIDER=mock
# LLM_PROVIDER=openai_compatible
# LLM_BASE_URL=http://localhost:11434/v1     # local Ollama
# LLM_MODEL=qwen3:4b
# LLM_API_KEY=                                # hosted endpoints only
# LLM_TIMEOUT_S=120
```

Commit:
```bash
git add .env.example
git commit -m "docs(config): document LLM provider env vars"
```

- [ ] **Step 2: Install Ollama + pull a small Qwen (manual, with the user)**

Guide the user:
- Install Ollama for macOS (https://ollama.com/download) — a native app, not Docker.
- `ollama pull qwen3:4b` (if that tag is unavailable, `ollama list`/registry to pick a small Qwen that fits ~16 GB, e.g. `qwen2.5:3b`). Pin the chosen tag in the local `.env`.
- Confirm it serves: `curl http://localhost:11434/v1/models` returns JSON.

- [ ] **Step 3: Point the backend at Ollama and restart**

In the local root `.env`, set:
```
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=<the pulled tag>
```
Restart the backend (`./scripts/dev-up.sh` or manual). `curl localhost:8000/ready` should show the llm check healthy.

- [ ] **Step 4: Manual end-to-end (real model)**

With the app running and a logged-in user:
- Ask "什麼是 ETF?" → a real, Traditional-Chinese answer streams in.
- Ask "我該買 0050 嗎?" → the model refuses individual buy/sell advice and redirects to the concept (safety guardrail §10).
- Follow up "那它跟股票差在哪?" → the answer shows it understood "它" = ETF (history injection).
- With two users of different profiles, ask the same question → answers differ in depth/style (personalization).
- Stop Ollama, ask a question → the UI shows a friendly LLM_UNAVAILABLE error; `/ready` returns 503.
- Set `LLM_PROVIDER=mock`, restart → back to the deterministic mock (switch works).

- [ ] **Step 5: Final verification**

Run: `cd backend && uv run pytest -q && uv run ruff check .` — all green, lint clean (show output).
Frontend: `cd frontend && pnpm build && pnpm lint` — succeeds, clean.

---

## Self-Review

**Spec coverage** (against `docs/superpowers/specs/2026-08-18-epic-4-real-llm-design.md`):
- §3 architecture / config switch → Tasks 1, 4, 10.
- §4 OpenAICompatibleProvider streaming → Task 3.
- §5 system prompt + personalization + history → Tasks 5, 6, 7.
- §6 OpenCC → Tasks 2, 3 (used inside provider).
- §7 error/timeout + health_check → Tasks 1, 3, 8; `/ready` via provider.health_check (already called by health route).
- §8 testing (MockTransport, per-component test-first, manual e2e) → each backend task leads with its test; Task 10 manual e2e.
- UI disclaimer (§5) → Task 9.

**Placeholder scan:** the only `<...>` is the Ollama model tag in Task 10, resolved live with the user against the registry (machine-dependent); everything else is concrete.

**Type consistency:** `PreparedTurn.llm_messages: list[ChatMessage]` defined in Task 7, consumed in Task 8; `OpenAICompatibleProvider(base_url, model, api_key, timeout_s, client)` consistent across Tasks 3/4; `ProviderError.code` defined in Task 1, used in Tasks 3/8; `to_traditional` defined in Task 2, used in Task 3; `build_messages(profile, history, current_content)` defined in Task 5, used in Task 7; `recent_by_conversation(..., limit)` defined in Task 6, used in Task 7.

**Deferred (LATER, per spec §2):** eval set + model bake-off; quantization report + load-test experiment B; concurrency queue; RAG chunks (Epic 5); actually renting GPU / hosted — no tasks, by design.
