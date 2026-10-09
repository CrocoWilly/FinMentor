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
