"""Selects and builds the LLM provider from settings.

The one place that knows about concrete provider classes. Everything else receives an
`LLMProvider` and stays backend-agnostic, so swapping mock ↔ real is a config change.
"""

from app.config import Settings

from .base import LLMProvider
from .mock import MockProvider
from .openai_compatible import OpenAICompatibleProvider


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockProvider(
            response=settings.mock_response,
            first_token_delay_ms=settings.mock_first_token_delay_ms,
            inter_token_delay_ms=settings.mock_inter_token_delay_ms,
        )
    if settings.llm_provider == "openai_compatible":
        # Serves local Ollama, self-hosted vLLM, and hosted endpoints through one
        # OpenAI-compatible client — they differ by base_url only (ADR-0005).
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
    raise ValueError(f"Unknown llm_provider: {settings.llm_provider!r}")
