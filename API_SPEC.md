# FinMentor API Specification

> **Status: baseline specification, frozen 2026-07-22.** Written before any code existed
> and not updated since. It is kept as the original design record, not as a description of
> the current system. Where this file disagrees with
> `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` (the MVP design doc), **the
> design doc wins** — see `CLAUDE.md`. Per-epic convergence lives in
> `docs/superpowers/specs/`, and individual decisions in `docs/adr/`.
>
> Still current and actively referenced: §3 error format and code taxonomy, §4 pagination,
> §7 SSE event names, §11 health endpoints, §12 security requirements.
>
> | Section | Superseded by |
> |---|---|
> | §6 Conversation APIs | design §6.3 — the model is chosen server-side; clients may not send `model_provider` / `model_name` |
> | §7 Message and Chat Streaming | design §6.1 adds `GET .../messages` returning `retrieval_sources`; §6.2 defines the duplicate-`client_message_id` 409. The `citation` payload carries `page_start`/`page_end`, not `page_number` (Epic 5 spec §4.4) |
> | §10 Document Management APIs | ADR-0006 — specified and deliberately **not implemented**; ingestion is a CLI script |
> | §8 Quiz APIs, §9 Learning Progress APIs | not built yet (Epics 6–7) |

Version: v1.0  
Audience: Claude Code / Codex / AI Coding Agents  
Base path: `/api`

---

# 1. General Principles

1. All user-related endpoints require authentication.
2. Users may only access resources that belong to their own account.
3. All request and response bodies use JSON unless the response is a stream.
4. Chat streaming uses Server-Sent Events (SSE).
5. All timestamps use ISO 8601 UTC format.
6. All IDs use UUID strings.
7. All errors use one consistent error format.
8. Write endpoints that may be retried should support idempotency where practical.
9. Business logic must not be placed inside API route handlers.

# 2. Authentication

Authentication provider: Supabase Auth

```text
Next.js
→ Supabase Auth
→ Access Token
→ FastAPI Authorization Header
→ Token Verification
→ Current User Context
```

Required header:

```http
Authorization: Bearer <access_token>
```

The backend derives `current_user_id` from the verified token. The client must never submit another user's `user_id`.

# 3. Standard Error Format

```json
{
  "code": "CONVERSATION_NOT_FOUND",
  "message": "Conversation not found.",
  "details": null,
  "request_id": "uuid"
}
```

Required error codes:

- `UNAUTHORIZED`
- `FORBIDDEN`
- `VALIDATION_ERROR`
- `RESOURCE_NOT_FOUND`
- `CONVERSATION_NOT_FOUND`
- `MESSAGE_NOT_FOUND`
- `QUIZ_NOT_FOUND`
- `INVALID_QUIZ_ANSWER`
- `LLM_UNAVAILABLE`
- `LLM_TIMEOUT`
- `RETRIEVAL_FAILED`
- `DOCUMENT_NOT_FOUND`
- `DOCUMENT_PROCESSING_FAILED`
- `DATABASE_ERROR`
- `INTERNAL_ERROR`

HTTP conventions:

- 400 invalid request
- 401 unauthenticated
- 403 forbidden
- 404 not found
- 409 conflict or duplicate submission
- 422 validation failure
- 500 internal error
- 503 dependency unavailable

# 4. Pagination

Use cursor pagination for conversations and messages.

```http
GET /api/conversations?limit=20&cursor=<cursor>
```

```json
{
  "items": [],
  "next_cursor": null
}
```

Default `limit = 20`; maximum `limit = 100`.

# 5. Learning Profile APIs

## 5.1 Get Learning Profile

```http
GET /api/learning/profile
```

```json
{
  "id": "uuid",
  "experience_level": "beginner",
  "learning_goal": "investment_basics",
  "preferred_style": "real_life_examples",
  "created_at": "2026-07-17T05:00:00Z",
  "updated_at": "2026-07-17T05:00:00Z"
}
```

Valid `experience_level`:

- `beginner`
- `basic_knowledge`
- `completed_finance_course`

Valid `learning_goal`:

- `personal_finance`
- `investment_basics`
- `financial_products`
- `financial_news`

Valid `preferred_style`:

- `real_life_examples`
- `concise_bullets`
- `mathematical_explanation`

## 5.2 Update Learning Profile

```http
PATCH /api/learning/profile
```

```json
{
  "experience_level": "beginner",
  "learning_goal": "investment_basics",
  "preferred_style": "real_life_examples"
}
```

# 6. Conversation APIs

## 6.1 Create Conversation

```http
POST /api/conversations
```

```json
{
  "title": "ETF basics",
  "model_provider": "ollama",
  "model_name": "configured-model"
}
```

## 6.2 List Conversations

```http
GET /api/conversations?limit=20&cursor=<cursor>
```

Sort by `updated_at DESC`.

## 6.3 Get Conversation

```http
GET /api/conversations/{conversation_id}
```

Ownership rule:

```text
conversation.id = requested_id
AND conversation.user_id = current_user_id
```

## 6.4 Delete Conversation

```http
DELETE /api/conversations/{conversation_id}
```

Behavior:

- Soft delete the conversation.
- Exclude deleted conversations from normal queries.
- Return `204 No Content`.

# 7. Message and Chat Streaming API

## 7.1 Send Message

```http
POST /api/conversations/{conversation_id}/messages
```

Response type: `text/event-stream`

```json
{
  "content": "Is an ETF the same as a stock?",
  "client_message_id": "uuid",
  "regenerate_from_message_id": null
}
```

Rules:

- `client_message_id` must be unique.
- Repeated requests must not create duplicate user messages.
- Validate conversation ownership.
- Save the user message before model generation.
- Persist the assistant message and its final status.

## 7.2 SSE Event Lifecycle

### start

```text
event: start
data: {"user_message_id":"uuid","assistant_message_id":"uuid"}
```

### retrieval

```text
event: retrieval
data: {"status":"completed","count":3}
```

### token

```text
event: token
data: {"content":"An ETF"}
```

### citation

```text
event: citation
data: {
  "document_id":"uuid",
  "document_title":"ETF and Mutual Funds",
  "page_number":12,
  "chunk_id":"uuid",
  "chunk_type":"table",
  "preview":"A stock represents ownership in one company..."
}
```

### metadata

```text
event: metadata
data: {
  "provider":"ollama",
  "model":"configured-model",
  "time_to_first_token_ms":620,
  "total_latency_ms":2100,
  "tokens_generated":180,
  "tokens_per_second":28.4
}
```

### done

```text
event: done
data: {"assistant_message_id":"uuid","status":"completed"}
```

### error

```text
event: error
data: {
  "code":"LLM_TIMEOUT",
  "message":"The model took too long to respond.",
  "request_id":"uuid"
}
```

## 7.3 Cancellation

If the frontend cancels the stream:

- Attempt to cancel the provider request.
- Mark assistant message as `cancelled`.
- Preserve partial text.
- Do not update learning progress from incomplete output.

## 7.4 Failure Handling

If retrieval fails but LLM remains available:

- Continue only if product policy permits ungrounded answers.
- State that references were unavailable.
- Emit warning metadata.

If LLM fails:

- Mark assistant message as `failed`.
- Preserve the user message.
- Allow retry or regeneration.

# 8. Quiz APIs

## 8.1 Generate Quiz

```http
POST /api/quizzes/generate
```

```json
{
  "conversation_id": "uuid",
  "topic_id": "uuid",
  "source_message_id": "uuid",
  "difficulty": "beginner"
}
```

Policy:

1. Use curated question bank when available.
2. Otherwise generate with LLM.
3. Persist the quiz before returning it.

Do not return `correct_answer` before submission.

## 8.2 Submit Quiz Answer

```http
POST /api/quizzes/{quiz_id}/answer
```

```json
{
  "selected_answer": "B"
}
```

```json
{
  "attempt_id": "uuid",
  "is_correct": true,
  "correct_answer": "B",
  "explanation": "An ETF usually represents a basket of assets.",
  "topic_progress": {
    "status": "understood",
    "mastery_score": 0.8
  }
}
```

Rules:

- Store every attempt.
- Never overwrite attempts.
- Allow repeated attempts.
- Update progress after every attempt.

# 9. Learning Progress APIs

## 9.1 Get Progress

```http
GET /api/learning/progress
```

## 9.2 Get Recommendation

```http
GET /api/learning/recommendation
```

Recommendation response must include topic and reason.

# 10. Document Management APIs

These endpoints are admin/developer-only for the MVP.

## 10.1 Upload Document

```http
POST /api/admin/documents
```

Content type: `multipart/form-data`

Fields:

- `file`
- `title`
- `topic_id`
- `source_name`

Behavior:

1. Store PDF in object storage.
2. Create `documents` row.
3. Return immediately with `uploaded` status.
4. Do not block until parsing and embedding finish.

## 10.2 Process Document

```http
POST /api/admin/documents/{document_id}/process
```

Processing includes:

- text extraction
- table extraction
- caption extraction
- page metadata
- chunk creation
- embedding generation

## 10.3 Get Processing Status

```http
GET /api/admin/documents/{document_id}/status
```

Valid statuses:

- `uploaded`
- `processing`
- `completed`
- `failed`
- `outdated`

## 10.4 Delete Document

```http
DELETE /api/admin/documents/{document_id}
```

Behavior:

- Delete stored file.
- Hard delete related pages, chunks, and embeddings.

# 11. Health Endpoints

## 11.1 Liveness

```http
GET /health
```

Only verifies API process is running.

## 11.2 Readiness

```http
GET /ready
```

Checks:

- database
- LLM endpoint
- storage

Return HTTP 503 when a required dependency is unavailable.

# 12. Security Requirements

1. Validate requests with Pydantic.
2. Verify Supabase tokens.
3. Enforce ownership at service or repository layer.
4. Never accept `user_id` for user-owned writes.
5. Sanitize Markdown on frontend.
6. Do not expose prompts or stack traces.
7. Do not expose storage credentials.
8. Restrict document endpoints to admin/development mode.
9. Restrict CORS to known origins.

# 13. Minimum API Tests

- Unauthorized access rejection
- Conversation ownership enforcement
- Cursor pagination
- Idempotent message submission
- SSE happy path
- SSE failure path
- Quiz persistence
- Progress update after quiz
- Document status transition
- Readiness failure when a dependency is unavailable
