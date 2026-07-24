# Load Test — Experiment A: backend pipeline capacity

Date: 2026-07-24
Harness: `backend/scripts/loadtest.py`
Related: design doc §11.5, ADR-0005

## Purpose

Isolate the FastAPI + SSE pipeline from the language model. By serving requests through
MockProvider (a deterministic in-process fake with configurable delays), the model
variable is removed, so any change in latency as concurrency rises is attributable to the
**pipeline**, not the model. This answers one question: *when N students stream at once,
is the backend the bottleneck, or is it idle and waiting on the model?*

Experiment B (Epic 4) points the same harness at a real vLLM endpoint to find the true
GPU ceiling. Isolating A first means B's numbers can be attributed cleanly to the GPU.

## Setup

- Machine: M4 MacBook Air, 16 GB (dev machine — not representative of production hardware).
- Server: `uvicorn app.main:app` with `MOCK_FIRST_TOKEN_DELAY_MS=400`,
  `MOCK_INTER_TOKEN_DELAY_MS=35`. Mock response ≈ 38 characters, so the expected
  single-stream baseline is TTFT ≈ 400 ms and total ≈ 400 + 37×35 ≈ 1700 ms.
- Harness: 40 requests per level, holding N concurrent via a semaphore. Metric of record
  is TTFT (time to first `token` event), which generic load tools measure poorly because
  they time request completion, not first byte.

## Results

```
conc. | TTFT p50 | TTFT p95 | tot p95ms | tok/s | errors
----------------------------------------------------------
    1 |      404 |      405 |      1751 |    21.7 |   0.0%
    5 |      407 |      411 |      1769 |    21.6 |   0.0%
   10 |      412 |      417 |      1775 |    21.5 |   0.0%
   20 |      420 |      436 |      1795 |    21.3 |   0.0%
   40 |      428 |      434 |      1820 |    21.0 |   0.0%
```

## Interpretation

**TTFT is essentially flat from 1 to 40 concurrent streams** (404 → 428 ms p50; +24 ms,
~6%). Errors stay at 0% and throughput barely moves. The pipeline is *not* the bottleneck.

Why: MockProvider's delays use `asyncio.sleep`, which is non-blocking — it yields the event
loop instead of occupying a thread. 40 concurrent streams that are mostly "waiting" cost
almost nothing on a single async worker, so they do not queue behind one another. This is
the payoff of the async design (ADR-0002): concurrency is cheap precisely because the
expensive part (generation) is I/O-shaped, not CPU-shaped, from the pipeline's point of
view.

The small, steady TTFT creep (~0.6 ms per added concurrent stream) is event-loop scheduling
overhead, not saturation — there is no knee in the curve within this range.

**Consequence for the architecture:** the concurrency ceiling for FinMentor will be set by
the model/GPU, not by FastAPI. Effort to raise capacity belongs at the inference layer
(quantisation, batching, an autoscaled/queued GPU — ADR-0005), not in optimising the web
tier. Experiment B will measure where that real ceiling is.

## Caveats

- The chat endpoint does not yet touch the database (persistence is Epic 3). When it does,
  re-run this experiment: a blocking or pool-exhausting DB call would show up here as a TTFT
  knee, which is exactly what this harness is designed to catch.
- Single-worker uvicorn on a laptop. Absolute numbers are not production figures; the
  *shape* of the curve (flat) is the finding.
- These delays imitate a fast model. Real per-token timing comes from Experiment B.
