"""Selects and builds the embedding provider from settings.

Mirrors providers/factory.py: the one place that names concrete classes, so swapping
mock <-> real is a config change (ADR-0007).
"""

from app.config import Settings

from .embedding_base import EmbeddingProvider
from .embedding_mock import MockEmbeddingProvider


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "mock":
        return MockEmbeddingProvider(dimension=settings.embedding_dimension)
    if settings.embedding_provider == "openai_compatible":
        if not settings.embedding_base_url or not settings.embedding_model:
            raise ValueError(
                "EMBEDDING_BASE_URL and EMBEDDING_MODEL are required when "
                "EMBEDDING_PROVIDER=openai_compatible."
            )
        from .embedding_openai import OpenAICompatibleEmbeddingProvider

        return OpenAICompatibleEmbeddingProvider(
            base_url=settings.embedding_base_url,
            model=settings.embedding_model,
            dimension=settings.embedding_dimension,
            api_key=settings.embedding_api_key,
            timeout_s=settings.embedding_timeout_s,
        )
    raise ValueError(f"Unknown embedding_provider: {settings.embedding_provider!r}")
