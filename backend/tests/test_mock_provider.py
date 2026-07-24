"""MockProvider behaviour: deterministic output and configurable timing.

These properties are what make the mock usable as test infrastructure and as the load
generator for experiment A, so they are verified explicitly.
"""

from app.providers.base import ChatMessage
from app.providers.mock import MockProvider


async def _collect(provider: MockProvider) -> list[str]:
    return [chunk async for chunk in provider.stream_chat([ChatMessage("user", "x")])]


async def test_streams_the_full_response_one_char_per_chunk():
    provider = MockProvider(response="ETF 是一籃子資產。")
    chunks = await _collect(provider)
    assert "".join(chunks) == "ETF 是一籃子資產。"
    assert len(chunks) == len("ETF 是一籃子資產。")


async def test_output_is_independent_of_input():
    provider = MockProvider(response="A B C")
    out_a = [c async for c in provider.stream_chat([ChatMessage("user", "什麼是 ETF?")])]
    out_b = [c async for c in provider.stream_chat([ChatMessage("user", "債券呢?")])]
    assert out_a == out_b  # deterministic — required for assertable tests


async def test_applies_configurable_delays(monkeypatch):
    # Patch sleep so the test records requested durations instead of actually waiting —
    # deterministic and instant, no flaky wall-clock assertions.
    recorded: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr("app.providers.mock.asyncio.sleep", fake_sleep)

    provider = MockProvider(response="abc", first_token_delay_ms=500, inter_token_delay_ms=100)
    await _collect(provider)

    # One first-token delay, then one inter-token delay before each of the 2 later chars.
    assert recorded[0] == 0.5
    assert recorded[1:] == [0.1, 0.1]
