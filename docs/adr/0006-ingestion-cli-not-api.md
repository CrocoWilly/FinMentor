# ADR-0006: Document ingestion via CLI script, not HTTP API

- Status: Accepted
- Date: 2026-07-23

## Context

The knowledge base is built by ingesting PDFs and Markdown: extract text and page
numbers, chunk, embed, store. The baseline API spec (§10) defined admin HTTP endpoints
for upload → process → status, with the requirement that upload "return immediately, not
block" — implying background processing. But parsing and embedding 500 pages takes
minutes, and the backend is required to be stateless and to add no extra services. The
only operator of ingestion is the maintainer; the inspiring course has ended and no
teachers or students will upload material.

## Decision

Ingestion is a foreground CLI script (`scripts/ingest.py`) supporting `--file`, `--dir`,
and `--reindex`, sharing the same `DocumentIngestionService` the API would have used. The
HTTP endpoints in API_SPEC §10 are retained as "Designed — Deferred": specified and
justified, not implemented.

## Alternatives considered

- **Implement the admin HTTP endpoints with `BackgroundTasks`** — the likely shortcut
  within four weeks. But on a stateless host, the container can be recycled mid-task
  (free-tier sleep, redeploy), leaving documents stuck in `processing` with no retry.
  The fix — a job queue + worker (`document_processing_jobs`) — is explicitly P1.
  Shipping a known-silent-failure path is worse than not shipping it.
- **Implement endpoints + a real job queue now** — correct, but only pays off if a second
  person uploads material, which will not happen. Pure cost.
- **Endpoints without a UI** — then ingestion is driven by `curl`, which is a worse CLI
  than an actual CLI, while carrying every cost of the HTTP path.

## Consequences

- Running locally, the script uses the local Ollama/BGE-M3 to embed, so **populating the
  knowledge base needs no cloud GPU at all**.
- No admin-role machinery is needed (`users` has no `role`), and a file-upload attack
  surface is removed.
- The capability is not lost: logic lives in the service, so exposing an endpoint later
  is a thin route layer plus the deferred job queue.
- The design and rationale remain visible in the spec — a deliberate "designed then
  declined" record, which is itself a portfolio signal.
- Revisit if the product ever opens to non-technical uploaders (e.g. instructors).
