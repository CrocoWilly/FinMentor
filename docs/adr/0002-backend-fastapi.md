# ADR-0002: Backend — FastAPI

- Status: Accepted
- Date: 2026-07-23

## Context

The backend orchestrates LLM inference, RAG retrieval, and relational product data. It
must stream tokens to the client over SSE, call model endpoints asynchronously, and sit
naturally in the Python AI/ML ecosystem (embeddings, PDF parsing, tokenisers). It should
also be stateless enough to deploy to a cheap cloud host.

## Decision

FastAPI with SQLAlchemy (ORM), Alembic (migrations), Pydantic (validation), and httpx
(async HTTP to model and embedding endpoints).

## Alternatives considered

- **Django / DRF** — batteries-included and mature, but heavyweight for a modular
  monolith, and its sync-first request model fights the streaming/async workload.
  We do not need Django's admin or ORM-coupled conventions.
- **Node/NestJS (single language with the frontend)** — one language across the stack
  is tempting, but the RAG pipeline (embeddings, PDF text extraction, tokenisation)
  lives in Python. Splitting inference tooling from the web layer would cost more than
  the shared-language benefit.
- **Go** — excellent concurrency and throughput, but distance from the Python ML
  ecosystem and a steeper path for a beginner outweigh the performance headroom at
  this scale.

## Consequences

- Async streaming (SSE) and provider calls are first-class; TTFT and per-stream token
  rate are measurable in-process (already modelled in the `messages` table).
- Auto-generated OpenAPI docs come for free, aiding both development and the demo.
- SQLAlchemy + Alembic commit us to explicit, versioned schema changes (see ADR-0004),
  never ad-hoc DB edits.
- Being Python, CPU-bound work (if any) needs care not to block the event loop; RAG
  embedding at request time is offloaded to the embedding provider, not done inline.
