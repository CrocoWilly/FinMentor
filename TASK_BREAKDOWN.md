# TASK_BREAKDOWN.md

> **Status: baseline specification, frozen 2026-07-22.** Written before any code existed
> and not updated since. It is kept as the original design record, not as a description of
> the current system. Where this file disagrees with
> `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` (the MVP design doc), **the
> design doc wins** — see `CLAUDE.md`. Per-epic convergence lives in
> `docs/superpowers/specs/`, and individual decisions in `docs/adr/`.
>
> This is the original epic sketch. The task breakdowns actually used for implementation live
> in `docs/superpowers/plans/`, one per epic, and differ substantially — each is derived from
> that epic's design spec rather than from this file. Epic numbering still matches.

# Epic 1 - Foundation

## Task 1.1 Repository Setup
Acceptance:
- frontend and backend folders created
- Docker Compose created
- README initialized

## Task 1.2 Development Environment
Acceptance:
- frontend runs
- backend runs
- database connects

---

# Epic 2 - Authentication

## Task 2.1 Supabase Auth
Acceptance:
- sign in
- sign out
- protected routes

## Task 2.2 User Profile
Acceptance:
- onboarding completed
- profile persisted

---

# Epic 3 - Chat System

## Task 3.1 Conversation CRUD
Acceptance:
- create
- list
- delete
- retrieve

## Task 3.2 Chat UI
Acceptance:
- send message
- display history
- loading state

## Task 3.3 Streaming
Acceptance:
- token streaming works
- cancellation works

---

# Epic 4 - LLM Integration

## Task 4.1 LLM Provider Interface
Acceptance:
- provider abstraction exists

## Task 4.2 Ollama Provider
Acceptance:
- remote endpoint works
- streaming works

## Task 4.3 Mock Provider
Acceptance:
- frontend development without GPU

---

# Epic 5 - Knowledge Base & RAG

## Task 5.1 Financial Documents
Acceptance:
- documents created

## Task 5.2 Embedding Pipeline
Acceptance:
- indexing script works

## Task 5.3 Retrieval Service
Acceptance:
- top-k retrieval works

---

# Epic 6 - Quiz

## Task 6.1 Quiz Generation
Acceptance:
- multiple choice question generated

## Task 6.2 Quiz Submission
Acceptance:
- answer stored
- feedback displayed

---

# Epic 7 - Learning Progress

## Task 7.1 Topic Tracking
Acceptance:
- topic status updated

## Task 7.2 Dashboard
Acceptance:
- progress displayed
- recommendations displayed

---

# Epic 8 - Deployment

## Task 8.1 Frontend Deployment
Acceptance:
- Vercel deployment works

## Task 8.2 Backend Deployment
Acceptance:
- cloud API works

## Task 8.3 Database Deployment
Acceptance:
- production database connected

## Task 8.4 Remote GPU Integration
Acceptance:
- cloud backend communicates with GPU inference endpoint

---

# Epic 9 - Testing

## Task 9.1 Backend Tests
Acceptance:
- critical services tested

## Task 9.2 Frontend Tests
Acceptance:
- important UI tested

## Task 9.3 End-to-End Demo
Acceptance:
1. Login
2. Ask question
3. Receive answer
4. Complete quiz
5. View dashboard

---

# Priority

P0
- Authentication
- Chat
- Ollama integration
- RAG
- Quiz
- Dashboard

P1
- Model metrics
- Conversation summary
- Benchmark

P2
- vLLM migration
- Quantization evaluation
