"""The embedding seam: a deterministic in-process provider, a config-selected factory,
and the batch-size contract that stops vectors being paired with the wrong text."""

import pytest

from app.config import Settings
from app.providers.embedding_base import EmbeddingBatchMismatchError
from app.providers.embedding_factory import build_embedding_provider
from app.providers.embedding_mock import MockEmbeddingProvider


async def test_mock_is_deterministic_and_right_dimension():
    provider = MockEmbeddingProvider(dimension=1024)
    first = await provider.embed_query("什麼是 ETF?")
    second = await provider.embed_query("什麼是 ETF?")
    assert first == second
    assert len(first) == 1024


async def test_mock_discriminates_between_different_texts():
    # Threshold tests are meaningless if every text maps to the same vector.
    provider = MockEmbeddingProvider()
    a = await provider.embed_query("債券的存續期間")
    b = await provider.embed_query("股票的本益比")
    assert a != b


async def test_mock_embeds_a_batch_one_vector_per_text():
    provider = MockEmbeddingProvider()
    vectors = await provider.embed_documents(["一", "二", "三"])
    assert len(vectors) == 3
    assert all(len(v) == 1024 for v in vectors)


async def test_mock_batch_matches_single_for_the_same_text():
    provider = MockEmbeddingProvider()
    [batched] = await provider.embed_documents(["複利"])
    assert batched == await provider.embed_query("複利")


def test_factory_builds_mock_by_default():
    provider = build_embedding_provider(Settings(embedding_provider="mock"))
    assert provider.name == "mock"
    assert provider.dimension == 1024


def test_factory_rejects_unknown_provider():
    with pytest.raises(ValueError, match="Unknown embedding_provider"):
        build_embedding_provider(Settings(embedding_provider="nope"))


def test_factory_requires_url_and_model_for_openai_compatible():
    # Fail fast at startup rather than on the first ingest, which happens minutes later.
    with pytest.raises(ValueError, match="EMBEDDING_BASE_URL"):
        build_embedding_provider(Settings(embedding_provider="openai_compatible"))


def test_batch_mismatch_error_is_a_provider_error():
    # Review Focus 2: a provider returning the wrong count must raise, never be zipped.
    from app.providers.errors import ProviderError

    assert issubclass(EmbeddingBatchMismatchError, ProviderError)
