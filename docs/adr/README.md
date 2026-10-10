# Architecture Decision Records

Each ADR captures one significant decision: the constraints that forced it, the option
chosen, the options rejected and why, and the consequences accepted. ADRs are immutable
once accepted — a reversal is a new ADR that supersedes the old one, never an edit.

Format: `Status · Context · Decision · Alternatives considered · Consequences`.
The last two sections carry the reasoning; a decision without stated alternatives and
consequences is an assertion, not a record.

| ADR | Title | Status |
|-----|-------|--------|
| [0001](0001-frontend-nextjs.md) | Frontend: Next.js + React | Accepted |
| [0002](0002-backend-fastapi.md) | Backend: FastAPI | Accepted |
| [0003](0003-auth-supabase.md) | Authentication: Supabase Auth | Accepted |
| [0004](0004-database-postgres-pgvector.md) | Database: PostgreSQL + pgvector | Accepted |
| [0005](0005-inference-path.md) | Inference path: local → rented GPU → US-hosted fallback | Accepted |
| [0006](0006-ingestion-cli-not-api.md) | Document ingestion via CLI script, not HTTP API | Accepted |
| [0007](0007-embedding-bge-m3.md) | Embedding: BGE-M3, separately abstracted | Accepted |
| [0008](0008-traditional-chinese-opencc.md) | Traditional-Chinese output via OpenCC post-processing | Accepted |
| [0009](0009-quiz-driven-progress.md) | Learning progress is quiz-driven | Accepted |
| [0010](0010-ownership-in-service-layer.md) | Ownership enforced in service layer, not RLS | Accepted |
| [0011](0011-decoupled-identity-no-fk-to-auth-users.md) | Decoupled identity — no FK from `public.users` to `auth.users` | Accepted |
| [0012](0012-retrieval-dense-only.md) | Retrieval: dense vectors only, with a similarity threshold | Accepted |
| [0013](0013-chunking-merge-pages-extract-tables.md) | Chunking: merge adjacent pages, extract tables structurally | Accepted |

See `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` for the design these
decisions serve.
