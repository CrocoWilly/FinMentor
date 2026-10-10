# FinMentor Database Schema

> **Status: baseline specification, frozen 2026-07-22.** Written before any code existed
> and not updated since. It is kept as the original design record, not as a description of
> the current system. Where this file disagrees with
> `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` (the MVP design doc), **the
> design doc wins** — see `CLAUDE.md`. Per-epic convergence lives in
> `docs/superpowers/specs/`, and individual decisions in `docs/adr/`.
>
> **The schema is only true in `backend/alembic/versions/` and `backend/app/db/models/`.**
> Everything below is the original design, and the knowledge-base tables in particular have
> changed shape since.
>
> | Section | Superseded by |
> |---|---|
> | §11 documents | design §5.3 adds `source_type`; `mime_type` and `page_count` become nullable. Epic 5 spec §4.1 adds `UNIQUE(file_hash)` |
> | §12 document_pages | design §5.2 removes `page_image_path` |
> | §13 document_chunks | design §5.1 and **ADR-0013**: `page_id` and `chunk_index` are **removed**, `page_start` / `page_end` added, `bbox` removed, `embedding` fixed at `VECTOR(1024)`, `chunk_type` restricted to `text` and `table` |
> | §7 topics | design §5.4 |
> | §14 document_processing_jobs | deferred along with the ingestion endpoints (ADR-0006) |
> | §9 quizzes, §10 quiz_attempts | not built yet (Epic 6) |

Version: v1.0  
Database: PostgreSQL + pgvector  
Audience: Claude Code / Codex / AI Coding Agents

---

# 1. General Rules

1. Use UUID primary keys.
2. Use `TIMESTAMPTZ` for all timestamps.
3. Store time in UTC.
4. Use foreign keys and explicit delete behavior.
5. Use JSONB only for semi-structured data.
6. Frequently filtered, joined, or sorted values must be regular columns.
7. Use database constraints, not only application validation.
8. Use Alembic migrations for every schema change.
9. Store PDF binaries in object storage, not PostgreSQL.
10. Store embedding model/version metadata.

# 2. Entity Overview

```text
auth.users
    ↓
users
    ↓
learning_profiles

users
    ↓
conversations
    ↓
messages

users
    ↓
user_topic_progress
    ↓
topics

topics
    ↓
quizzes
    ↓
quiz_attempts

topics
    ↓
documents
    ↓
document_pages
    ↓
document_chunks
```

# 3. users

```text
id UUID PRIMARY KEY
email TEXT NOT NULL
display_name TEXT NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Rules:

- `id` equals Supabase Auth user ID.
- `email` is unique.
- Do not store authentication secrets.

# 4. learning_profiles

```text
id UUID PRIMARY KEY
user_id UUID NOT NULL
experience_level TEXT NOT NULL
learning_goal TEXT NOT NULL
preferred_style TEXT NOT NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Foreign key:

```text
user_id REFERENCES users(id) ON DELETE CASCADE
```

Constraint:

```text
UNIQUE(user_id)
```

# 5. conversations

```text
id UUID PRIMARY KEY
user_id UUID NOT NULL
title TEXT NOT NULL
title_source TEXT NOT NULL
model_provider TEXT NULL
model_name TEXT NULL
summary TEXT NULL
deleted_at TIMESTAMPTZ NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Valid `title_source`:

- `user`
- `generated`
- `fallback`

Indexes:

```text
INDEX(user_id, updated_at DESC)
INDEX(user_id, deleted_at)
```

Normal queries exclude deleted rows.

# 6. messages

```text
id UUID PRIMARY KEY
conversation_id UUID NOT NULL
client_message_id UUID NULL
role TEXT NOT NULL
content TEXT NOT NULL
status TEXT NOT NULL
topic_id UUID NULL
topic_confidence NUMERIC(5,4) NULL
topic_source TEXT NULL
retrieval_sources JSONB NULL
model_provider TEXT NULL
model_name TEXT NULL
time_to_first_token_ms INTEGER NULL
total_latency_ms INTEGER NULL
tokens_generated INTEGER NULL
tokens_per_second NUMERIC(10,2) NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Foreign keys:

```text
conversation_id REFERENCES conversations(id) ON DELETE CASCADE
topic_id REFERENCES topics(id) ON DELETE SET NULL
```

Valid roles:

- `user`
- `assistant`
- `system`

Valid status:

- `pending`
- `streaming`
- `completed`
- `failed`
- `cancelled`

Valid `topic_source`:

- `rule`
- `llm`
- `user`
- `unknown`

Constraint:

```text
UNIQUE(client_message_id)
```

Indexes:

```text
INDEX(conversation_id, created_at)
INDEX(topic_id, created_at)
INDEX(status)
```

# 7. topics

```text
id UUID PRIMARY KEY
slug TEXT NOT NULL
name TEXT NOT NULL
description TEXT NULL
difficulty TEXT NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Constraint:

```text
UNIQUE(slug)
```

Recommended slugs:

- `etf`
- `stocks`
- `bonds`
- `mutual_funds`
- `compound_interest`
- `risk_and_return`
- `diversification`
- `asset_allocation`
- `emergency_fund`
- `credit_and_debt`
- `insurance_basics`

# 8. user_topic_progress

```text
id UUID PRIMARY KEY
user_id UUID NOT NULL
topic_id UUID NOT NULL
status TEXT NOT NULL
interaction_count INTEGER NOT NULL DEFAULT 0
quiz_attempt_count INTEGER NOT NULL DEFAULT 0
correct_attempt_count INTEGER NOT NULL DEFAULT 0
last_score NUMERIC(5,4) NULL
mastery_score NUMERIC(5,4) NOT NULL DEFAULT 0
last_interaction_at TIMESTAMPTZ NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Foreign keys:

```text
user_id REFERENCES users(id) ON DELETE CASCADE
topic_id REFERENCES topics(id) ON DELETE CASCADE
```

Constraints:

```text
UNIQUE(user_id, topic_id)
CHECK(interaction_count >= 0)
CHECK(quiz_attempt_count >= 0)
CHECK(correct_attempt_count >= 0)
CHECK(mastery_score >= 0 AND mastery_score <= 1)
```

Valid status:

- `not_started`
- `learning`
- `understood`
- `needs_review`

This is derived dashboard state. Raw events remain in `messages` and `quiz_attempts`.

# 9. quizzes

```text
id UUID PRIMARY KEY
topic_id UUID NOT NULL
conversation_id UUID NULL
source_message_id UUID NULL
question TEXT NOT NULL
options JSONB NOT NULL
correct_answer TEXT NOT NULL
explanation TEXT NOT NULL
difficulty TEXT NOT NULL
generation_source TEXT NOT NULL
model_provider TEXT NULL
model_name TEXT NULL
created_at TIMESTAMPTZ NOT NULL
```

Valid `generation_source`:

- `question_bank`
- `llm`
- `manual`

Use JSONB for four answer options.

# 10. quiz_attempts

```text
id UUID PRIMARY KEY
quiz_id UUID NOT NULL
user_id UUID NOT NULL
selected_answer TEXT NOT NULL
is_correct BOOLEAN NOT NULL
created_at TIMESTAMPTZ NOT NULL
```

Rules:

- Store every attempt.
- Allow repeated attempts.
- Never overwrite old attempts.

# 11. documents

Represents one complete PDF source.

```text
id UUID PRIMARY KEY
topic_id UUID NULL
title TEXT NOT NULL
source_name TEXT NULL
file_name TEXT NOT NULL
storage_path TEXT NOT NULL
mime_type TEXT NOT NULL
page_count INTEGER NULL
file_hash TEXT NOT NULL
content_hash TEXT NULL
version INTEGER NOT NULL DEFAULT 1
processing_status TEXT NOT NULL
processing_error TEXT NULL
parser_name TEXT NULL
parser_version TEXT NULL
embedding_model TEXT NULL
embedding_version TEXT NULL
embedding_dimension INTEGER NULL
indexed_at TIMESTAMPTZ NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Valid `processing_status`:

- `uploaded`
- `processing`
- `completed`
- `failed`
- `outdated`

Rules:

- Store PDF in Supabase Storage or S3.
- Use `storage_path` for object path.
- Use `file_hash` to prevent duplicates.
- Use `content_hash` to detect parsed-content changes.
- Use `outdated` when PDF, parser, or embedding settings change.

Constraints:

```text
UNIQUE(file_hash)
CHECK(version >= 1)
CHECK(page_count IS NULL OR page_count >= 1)
```

# 12. document_pages

Represents one page of a PDF.

```text
id UUID PRIMARY KEY
document_id UUID NOT NULL
page_number INTEGER NOT NULL
raw_text TEXT NULL
page_image_path TEXT NULL
processing_status TEXT NOT NULL
created_at TIMESTAMPTZ NOT NULL
updated_at TIMESTAMPTZ NOT NULL
```

Foreign key:

```text
document_id REFERENCES documents(id) ON DELETE CASCADE
```

Valid status:

- `pending`
- `completed`
- `failed`

Constraint:

```text
UNIQUE(document_id, page_number)
CHECK(page_number >= 1)
```

Purpose:

- Preserve page references.
- Support PDF deep links.
- Support page reprocessing.
- Store optional rendered page images.

# 13. document_chunks

Represents one retrievable RAG unit.

```text
id UUID PRIMARY KEY
document_id UUID NOT NULL
page_id UUID NOT NULL
chunk_index INTEGER NOT NULL
sequence_index INTEGER NOT NULL
chunk_type TEXT NOT NULL
section_title TEXT NULL
content TEXT NOT NULL
token_count INTEGER NULL
embedding VECTOR(<configured_dimension>) NOT NULL
embedding_model TEXT NOT NULL
embedding_version TEXT NULL
bbox JSONB NULL
metadata JSONB NULL
created_at TIMESTAMPTZ NOT NULL
```

Foreign keys:

```text
document_id REFERENCES documents(id) ON DELETE CASCADE
page_id REFERENCES document_pages(id) ON DELETE CASCADE
```

Valid `chunk_type`:

- `text`
- `table`
- `figure_caption`
- `figure_description`

MVP requires:

- `text`
- `table`
- `figure_caption`

Constraints:

```text
UNIQUE(document_id, chunk_index)
CHECK(chunk_index >= 0)
CHECK(sequence_index >= 0)
CHECK(token_count IS NULL OR token_count >= 0)
```

Use `bbox` to preserve page position for future citation highlighting.

Vector index:

- Exact search is acceptable for MVP.
- Add HNSW or IVFFlat only when corpus size justifies it.
- Do not mix embedding dimensions in one vector index.

# 14. Optional document_processing_jobs

P1 table for retryable asynchronous ingestion.

```text
id UUID PRIMARY KEY
document_id UUID NOT NULL
status TEXT NOT NULL
attempt_number INTEGER NOT NULL DEFAULT 1
started_at TIMESTAMPTZ NULL
completed_at TIMESTAMPTZ NULL
error_message TEXT NULL
parser_name TEXT NULL
parser_version TEXT NULL
created_at TIMESTAMPTZ NOT NULL
```

For MVP, processing status may remain on `documents`.

# 15. Optional learning_events

P1 analytics table.

```text
id UUID PRIMARY KEY
user_id UUID NOT NULL
event_type TEXT NOT NULL
topic_id UUID NULL
conversation_id UUID NULL
metadata JSONB NULL
created_at TIMESTAMPTZ NOT NULL
```

Suggested events:

- `question_asked`
- `example_requested`
- `simpler_explanation_requested`
- `quiz_started`
- `quiz_completed`

# 16. Delete Behavior Summary

```text
users
→ CASCADE learning_profiles
→ CASCADE conversations
→ CASCADE user_topic_progress
→ CASCADE quiz_attempts

conversations
→ CASCADE messages
→ SET NULL quizzes.conversation_id

documents
→ CASCADE document_pages
→ CASCADE document_chunks

topics
→ SET NULL documents.topic_id
→ CASCADE user_topic_progress
→ CASCADE quizzes
```

# 17. JSONB Usage Rules

Use JSONB for:

- message citations
- quiz options
- bounding boxes
- parser metadata
- model metadata

Do not use JSONB for:

- user ownership
- topic IDs
- conversation relationships
- statuses
- frequently filtered fields

# 18. Embedding Rules

1. Record embedding model, version, and dimension.
2. Do not mix incompatible dimensions.
3. If embedding settings change:
   - mark documents `outdated`,
   - regenerate chunks if needed,
   - regenerate embeddings,
   - update `indexed_at`.
4. Keep table chunks intact when practical.
5. Include nearby explanatory text with figure captions when available.

# 19. Document Ingestion Lifecycle

```text
uploaded
→ processing
→ completed
```

Failure:

```text
uploaded
→ processing
→ failed
```

Re-index:

```text
completed
→ outdated
→ processing
→ completed
```

Processing steps:

1. Upload PDF to object storage.
2. Create `documents` row.
3. Parse page by page.
4. Create `document_pages`.
5. Extract text, tables, and captions.
6. Normalize elements.
7. Create `document_chunks`.
8. Generate embeddings.
9. Mark document `completed`.
10. Save `indexed_at`.

# 20. Required Database Tests

- One learning profile per user
- Conversation ownership query behavior
- Unique `client_message_id`
- Soft-delete filtering
- Message status transitions
- Append-only quiz attempts
- Unique user-topic progress
- Document cascade deletion
- Unique page numbers
- Unique chunk indexes
- Mastery score range
- Duplicate PDF hash rejection
- Document processing status transitions
