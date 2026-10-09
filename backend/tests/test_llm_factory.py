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
