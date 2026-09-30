"""Chat turn measurement.

The timing the product reports (TTFT, tokens/sec — the same fields the `messages` table
stores and API_SPEC §7.2 emits). Kept in the service layer, not the route, so the numbers
are produced next to the streaming logic that measures them.
"""


def build_metadata(
    *,
    provider_name: str,
    model: str | None,
    start: float,
    first_token_at: float,
    end: float,
    tokens_generated: int,
) -> dict:
    """The metadata payload reported after a turn (API_SPEC §7.2)."""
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
