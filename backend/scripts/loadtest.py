"""Concurrent load test for the SSE chat pipeline (design doc §11.5).

Experiment A: point this at the backend running with MockProvider so the model variable
is removed, and measure how the FastAPI + SSE pipeline behaves as concurrent streams rise.
Experiment B: point the same script at a real vLLM-backed endpoint (Epic 4) to find the
true GPU ceiling. The metric that matters is time-to-first-token (TTFT), which generic
load tools measure poorly because they time request *completion*, not first byte.

Run (from backend/, with a server already up on :8000):
    uv run python scripts/loadtest.py --concurrency 1,5,10,20,40

The server should run with fixed mock delays so TTFT has a known baseline, e.g.:
    MOCK_FIRST_TOKEN_DELAY_MS=300 MOCK_INTER_TOKEN_DELAY_MS=20 uv run uvicorn app.main:app
"""

import argparse
import asyncio
import time
from dataclasses import dataclass

import httpx


@dataclass
class Result:
    ttft_ms: float | None  # time to first token
    total_ms: float
    tokens: int
    ok: bool


async def one_stream(client: httpx.AsyncClient, url: str, prompt: str) -> Result:
    start = time.monotonic()
    first_token_at: float | None = None
    tokens = 0
    saw_error = False
    try:
        async with client.stream(
            "POST", url, json={"content": prompt}, timeout=60.0
        ) as response:
            if response.status_code != 200:
                return Result(None, (time.monotonic() - start) * 1000, 0, ok=False)
            async for line in response.aiter_lines():
                if line.startswith("event: token"):
                    if first_token_at is None:
                        first_token_at = time.monotonic()
                    tokens += 1
                elif line.startswith("event: error"):
                    saw_error = True
    except (TimeoutError, httpx.HTTPError):
        return Result(None, (time.monotonic() - start) * 1000, tokens, ok=False)

    total_ms = (time.monotonic() - start) * 1000
    ttft_ms = (first_token_at - start) * 1000 if first_token_at else None
    return Result(ttft_ms, total_ms, tokens, ok=not saw_error and tokens > 0)


async def run_level(url: str, prompt: str, concurrency: int, total: int) -> list[Result]:
    """Issue `total` requests keeping ~`concurrency` in flight via a semaphore."""
    sem = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient() as client:

        async def guarded() -> Result:
            async with sem:
                return await one_stream(client, url, prompt)

        return await asyncio.gather(*(guarded() for _ in range(total)))


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    # Nearest-rank method: index of the smallest value >= p-th percentile.
    k = max(0, min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1))))
    return ordered[k]


def summarize(concurrency: int, results: list[Result]) -> str:
    ok = [r for r in results if r.ok]
    ttfts = [r.ttft_ms for r in ok if r.ttft_ms is not None]
    tok_rates = [
        r.tokens / (r.total_ms / 1000) for r in ok if r.total_ms > 0 and r.tokens > 0
    ]
    error_rate = 100 * (len(results) - len(ok)) / len(results) if results else 0.0
    return (
        f"{concurrency:>5} | "
        f"{percentile(ttfts, 50):>8.0f} | {percentile(ttfts, 95):>8.0f} | "
        f"{percentile([r.total_ms for r in ok], 95):>9.0f} | "
        f"{(sum(tok_rates) / len(tok_rates) if tok_rates else 0):>7.1f} | "
        f"{error_rate:>5.1f}%"
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description="SSE chat pipeline load test")
    parser.add_argument("--url", default="http://localhost:8000/api/chat/stream")
    parser.add_argument("--concurrency", default="1,5,10,20,40", help="comma-separated levels")
    parser.add_argument("--requests", type=int, default=40, help="requests per level (min)")
    parser.add_argument("--prompt", default="什麼是 ETF？")
    args = parser.parse_args()

    levels = [int(c) for c in args.concurrency.split(",")]

    print(f"Target: {args.url}")
    print(f"Prompt: {args.prompt!r}\n")
    print("conc. | TTFT p50 | TTFT p95 | tot p95ms | tok/s | errors")
    print("-" * 58)
    for level in levels:
        total = max(level, args.requests)
        results = await run_level(args.url, args.prompt, level, total)
        print(summarize(level, results))


if __name__ == "__main__":
    asyncio.run(main())
