# CLAUDE.md

Operating instructions for AI coding agents working in this repository.
Read this before making any change.

## What this project is

FinMentor is a personal AI financial mentor for students of a personal-finance
course: ask a question → personalised explanation → example → quiz → progress →
next-topic recommendation. Question-first, guided learning.

It is **not** a trading platform, stock-picker, financial advisor, LMS, or
portfolio tracker. See `FINMENTOR_PRD.md` §3 and §7 for the full non-goals list.

## Dual goal — optimise for both

1. **Product**: a stable, honest, end-to-end learning experience.
2. **Portfolio**: this repo is an interview artifact. Every decision must be
   defensible out loud. Six abilities are on display: schema design, API design,
   product mindset, system design, agent collaboration, and local inference.

There are **no real users** — the inspiring course has ended. "250 students" is a
design target only. Never write anything implying a live user base; back capacity
claims with the synthetic load tests in the design doc §11.5.

## Source of truth

`docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` is authoritative. Where
it conflicts with the baseline specs (`FINMENTOR_PRD.md`, `API_SPEC.md`,
`DATABASE_SCHEMA.md`, `TASK_BREAKDOWN.md`, `SYSTEM_ARCHITECTURE.md`), the design doc
wins. Architectural decisions live in `docs/adr/`.

The schema is only true in `backend/alembic/versions/` and `backend/app/db/models/`.
`DATABASE_SCHEMA.md` is the frozen 2026-07-22 design, not a description of the live
schema — several knowledge-base columns have since changed shape or been removed.

## Non-negotiables

- **Business logic never lives in route handlers.** Layer: API → Service →
  Repository → DB. Handlers only parse/validate input and shape responses.
- **Ownership is enforced in the service or repository layer**, never trusted from
  the client. Never accept a `user_id` for a user-owned write; derive it from the
  verified token.
- **LLM and embedding access go through provider abstractions.** Business code must
  never import a vendor SDK or hit Ollama/vLLM APIs directly. Only
  `OpenAICompatibleProvider` and `MockProvider` exist; providers differ by config
  (base_url), not by class.
- **The database is reached only through the backend.** We do not rely on Supabase
  RLS; ownership is enforced in code (see ADR-010).
- **Secrets come from environment variables.** Never hard-code endpoints, keys, or
  storage paths. Never commit `.env`.
- **Do not add features this project did not ask for.** Prefer a stable demo over
  feature count. When unsure, check the design doc before building.

## Output language

User-facing model output is **Traditional Chinese (繁體中文)**. Qwen-family models
drift into Simplified intermittently and the system prompt cannot fully prevent it,
so all model output passes through **OpenCC (`s2twp`)** post-processing before it
reaches the user or is persisted (see ADR-008). Code, comments, commits, and docs
are in English.

## Safety guardrails

This product explicitly disclaims being a financial advisor. The system prompt must
refuse individual buy/sell/timing advice ("should I buy 0050?") and redirect to the
underlying concept. A disclaimer is shown in the UI. The eval set includes leading
questions that verify refusal behaviour (design doc §10).

## Testing discipline

- **Critical business logic is written test-first** (red → green → refactor):
  ownership checks, progress formulas (mastery score, consecutive-correct,
  first-attempt-only scoring), the SSE event lifecycle (cancellation preserves
  partial text; failure preserves the user message), and idempotency
  (duplicate `client_message_id` creates no duplicate message).
- UI and boilerplate are **not** required to be test-first.
- `MockProvider` makes backend tests deterministic — no GPU in the test path. It
  must support configurable first-token delay and token rate so it can also drive
  load-test experiment A.
- The test database is Postgres + pgvector via Docker, never SQLite (we depend on
  pgvector and Postgres-specific constraints).
- Required test lists: `API_SPEC.md` §13 and `DATABASE_SCHEMA.md` §20.

## How to teach in this repo

The maintainer is a beginner building an interview portfolio and must be able to
defend every decision. Put explanation in **chat, `docs/`, and commit messages** —
explain the *why*, the data flow, and name the underlying concept. Do **not** put
teaching in code comments; keep comment density normal and idiomatic. Over-commented
code reads as junior to the very reviewers this repo targets.

## Toolchain

- **Python (backend)**: `uv`. Env, deps, and lockfile via `uv sync` / `uv add`.
  `uv.lock` is committed. Never use bare `pip install` into the project.
- **JS (frontend)**: `pnpm`. `pnpm-lock.yaml` is committed.
- **Migrations**: Alembic. Every schema change is a migration — never edit the DB
  by hand.
- **Backend**: FastAPI, SQLAlchemy, Pydantic, httpx.
- **Frontend**: Next.js (App Router), React, TypeScript, TailwindCSS, shadcn/ui,
  TanStack Query, Zod, Recharts.
- **DB**: PostgreSQL + pgvector. UUID primary keys, `TIMESTAMPTZ` in UTC.
- **Embedding**: BGE-M3, `VECTOR(1024)`.

## Repository layout

```
finmentor/
├── frontend/        Next.js app
├── backend/         FastAPI app (api/ service/ repository/ providers/)
├── knowledge/       curated source material (PDFs gitignored)
├── scripts/         ingest.py, load test harness
├── docs/
│   ├── adr/         architecture decision records
│   └── superpowers/specs/
├── docker-compose.yml
└── CLAUDE.md
```

## Conventions

- **Commits**: Conventional Commits (`type(scope): subject`). Body explains *why*,
  not *what*. Template in `.gitmessage.txt`.
- **No AI attribution anywhere**: never add a `Co-Authored-By: Claude` (or any AI)
  trailer, a "Generated with Claude Code" line, or any similar credit to commits, PR
  descriptions, PR/issue comments, code, or docs. This includes the GitHub co-author
  field — commits and PRs must not list Claude (or any AI) as an author or co-author.
- **Branches**: one feature branch per epic (`feat/epic-N-name`), merged via PR with
  `--no-ff`. No direct commits to `main`.
- **Naming**: Python `snake_case`; TypeScript `camelCase` for values,
  `PascalCase` for components/types. DB tables and columns `snake_case`.
- **Errors**: the single error format and code taxonomy in `API_SPEC.md` §3. Never
  leak prompts, stack traces, or storage credentials to clients.

## Before you claim something works

Run the verification and show the output. "Tests pass" requires a test run in the
transcript. Evidence before assertions.
