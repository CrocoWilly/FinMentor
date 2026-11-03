# FinMentor

A personal AI financial mentor for students learning personal finance: ask a question →
personalised explanation → example → quiz → progress → next-topic recommendation.
Question-first, guided learning. Built with Next.js, FastAPI, and PostgreSQL + pgvector,
with RAG over curated Chinese-language financial material and a swappable inference
backend (local → self-hosted GPU → US-hosted fallback).

> Status: in development. See `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md`
> for the authoritative design and `docs/adr/` for the decision records.

## Repository layout

```
frontend/   Next.js app (App Router, TypeScript)          — Epic 3
backend/    FastAPI app (api / service / repository / providers) — Epic 3
knowledge/  curated source material (PDFs gitignored)      — Epic 5
scripts/    ingest.py, load-test harness                   — Epic 5 / 1
docs/       adr/ and superpowers/specs/
docker-compose.yml   local Postgres + pgvector
```

## Prerequisites

- Docker Desktop (or any Docker-compatible runtime)
- `uv` (Python backend) and `pnpm` (frontend) — added in later epics

## Getting started

### 1. Database

Only the database runs in Docker; the backend and frontend run on the host for fast
hot-reload and connect to Postgres over `localhost`.

```bash
cp .env.example .env        # then edit POSTGRES_PASSWORD to a local value
docker compose up -d        # start Postgres 16 + pgvector
docker compose ps           # STATUS should show "healthy"
```

Verify the extensions are enabled:

```bash
docker compose exec db psql -U finmentor -d finmentor -c '\dx'
# expect: vector, pgcrypto, plpgsql
```

Common commands:

| Command | Effect |
|---------|--------|
| `docker compose up -d` | start in background |
| `docker compose logs -f db` | tail database logs |
| `docker compose down` | stop and remove the container (data survives) |
| `docker compose down -v` | also delete the volume — **wipes all data** |

The `vector` and `pgcrypto` extensions are enabled automatically on first startup by
`docker/postgres/init/001-extensions.sql`; that script runs only when the data volume is
first created.

### 2. Backend / 3. Frontend

Added in Epic 3. This section will document `uv sync` / `pnpm install` and the dev servers.

### 4. Populate the knowledge base

Course material lives in `knowledge/` and is gitignored — the PDFs are not redistributable.
Ingestion is a CLI script rather than an API (ADR-0006), and it runs entirely on the local
machine against local Ollama, so **populating the knowledge base needs no cloud GPU**.

```bash
ollama pull bge-m3

cd backend
EMBEDDING_PROVIDER=openai_compatible \
EMBEDDING_BASE_URL=http://localhost:11434/v1 \
EMBEDDING_MODEL=bge-m3 \
  uv run python -m scripts.ingest --dir ../knowledge
```

Re-running is a no-op — a file is identified by the SHA-256 of its bytes, so a renamed copy
is skipped too. Pass `--reindex` to rebuild a document and bump its version.

With `EMBEDDING_PROVIDER=mock` (the default) the chat works but retrieves nothing, because
the mock's vectors do not match a real model's. That is the intended dev default: tests and
offline work need no model.
