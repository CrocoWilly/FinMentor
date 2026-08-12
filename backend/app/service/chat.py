"""Chat orchestration.

Business logic for a chat turn: drive the provider and measure the timing the product
reports (TTFT, tokens/sec — the same fields the `messages` table stores and API_SPEC §7.2
emits). It yields *domain events* as `(name, data)` tuples and knows nothing about SSE or
HTTP; the route translates these into SSE frames. Keeping measurement here, not in the
route, is the API-logic-out-of-handlers rule (CLAUDE.md) applied to streaming.
"""

import time
from collections.abc import AsyncIterator

from app.providers.base import ChatMessage, LLMProvider

# Domain event: (event_name, payload). Matches the SSE lifecycle names in API_SPEC §7.2.
ChatEvent = tuple[str, dict]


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


async def stream_chat_events(
    provider: LLMProvider,
    messages: list[ChatMessage],
    *,
    model: str | None = None,
) -> AsyncIterator[ChatEvent]:
    start = time.monotonic()
    yield "start", {}  # Epic 3 will carry user_message_id / assistant_message_id here.

    first_token_at: float | None = None
    tokens_generated = 0

    async for chunk in provider.stream_chat(messages, model=model):
        if first_token_at is None:
            first_token_at = time.monotonic()
        tokens_generated += 1
        yield "token", {"content": chunk}

    end = time.monotonic()
    # If nothing streamed, fall back to end so timings stay well-defined.
    first_token_at = first_token_at or end

    yield "metadata", build_metadata(
        provider_name=provider.name,
        model=model,
        start=start,
        first_token_at=first_token_at,
        end=end,
        tokens_generated=tokens_generated,
    )

    yield "done", {"status": "completed"}  # Epic 3 adds assistant_message_id.
