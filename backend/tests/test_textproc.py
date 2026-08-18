"""OpenCC conversion guarantees Traditional-Chinese output (ADR-0008)."""

from app.providers.textproc import to_traditional


def test_converts_simplified_to_traditional():
    assert to_traditional("投资风险") == "投資風險"


def test_traditional_is_unchanged():
    assert to_traditional("投資風險") == "投資風險"


def test_empty_string():
    assert to_traditional("") == ""
