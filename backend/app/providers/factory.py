"""Selects and builds the LLM provider from settings.

The one place that knows about concrete provider classes. Everything else receives an
`LLMProvider` and stays backend-agnostic, so swapping mock ↔ real is a config change.
"""

from app.config import Settings

from .base import LLMProvider
from .mock import MockProvider


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockProvider(
            response=settings.mock_response,
            first_token_delay_ms=settings.mock_first_token_delay_ms,
            inter_token_delay_ms=settings.mock_inter_token_delay_ms,
        )
    if settings.llm_provider == "openai_compatible":
        # Added in Epic 4 — serves local Ollama, self-hosted vLLM, and hosted endpoints
        # through one OpenAI-compatible client (ADR-0005).
        raise NotImplementedError("OpenAICompatibleProvider arrives in Epic 4")
    raise ValueError(f"Unknown llm_provider: {settings.llm_provider!r}")
