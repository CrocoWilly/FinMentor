# FinMentor Product Requirements Document (PRD)

> **Status: baseline specification, frozen 2026-07-22.** Written before any code existed
> and not updated since. It is kept as the original design record, not as a description of
> the current system. Where this file disagrees with
> `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` (the MVP design doc), **the
> design doc wins** — see `CLAUDE.md`. Per-epic convergence lives in
> `docs/superpowers/specs/`, and individual decisions in `docs/adr/`.
>
> Still authoritative, and cited by `CLAUDE.md`: **§3 Product Positioning** and **§7 Non-goals**.
>
> | Section | Superseded by |
> |---|---|
> | §1 Product Vision | the course has ended and the product will not be deployed to those students. **There are no real users**; 250 is a design target only |
> | §8 Architecture Decision Records | `docs/adr/` — 13 numbered records, each with alternatives and consequences |
> | §12 Database Tables, §14 LLM Provider Interface | design §4–§5; the embedding provider is a *separate* abstraction (ADR-0007), which this file does not mention |
> | §16 Four Week Development Plan | superseded by what actually happened; see `git log` and `docs/superpowers/plans/` |

Version: v1.0  
Audience: Claude Code / Codex / AI Coding Agents

# 1. Product Vision

## Product Name
FinMentor – Personal AI Financial Mentor

## Product Story
This project originated from a real teaching experience. The creator served as a teaching assistant for a personal finance course with approximately 250 students and observed that many students:

- had little financial knowledge,
- were afraid to ask "basic" questions publicly,
- and could not receive enough personalized support.

FinMentor aims to give every student a private, always-available AI financial mentor.

# 2. Core Problems

## Primary Problem
Help students who are afraid to ask questions feel comfortable learning finance.

## Secondary Problem
Help students verify that they truly understand what they learned.

# 3. Product Positioning

FinMentor is:

- A question-first AI financial mentor
- A personalized teaching assistant
- A guided learning experience

FinMentor is NOT:

- A trading platform
- A stock recommendation system
- A financial advisor
- A complete LMS
- A portfolio management system

# 4. Product Form

Question-first + Guided Flow

Ask Question
→ Personalized Explanation
→ Example / Comparison
→ Quiz
→ Learning Progress Update
→ Recommend Next Topic

# 5. Supported Topics (MVP)

- ETF
- Stocks
- Bonds
- Mutual Funds
- Compound Interest
- Risk and Return
- Diversification
- Asset Allocation
- Emergency Fund
- Credit and Debt
- Insurance Basics

# 6. MVP Features

## Authentication
- Google Login or Email Login
- Protected routes
- User profile

## Onboarding
Collect:
- experience level
- learning goal
- preferred explanation style

## AI Mentor Chat
- Streaming response
- Multiple conversations
- Markdown rendering
- Message persistence
- Error handling
- Personalized explanations
- Suggest examples and quizzes

## RAG
Documents
→ Chunking
→ Embedding
→ pgvector
→ Top-K Retrieval
→ Prompt

## Quiz
- Multiple choice
- One correct answer
- Store attempts
- Show explanations

## Dashboard
- Topic progress
- Quiz history
- Recent activities
- Recommended next topics

# 7. Non-goals

Do NOT implement:
- Trading
- Real-time stock data
- Teacher dashboard
- Social features
- Subscriptions
- Mobile app
- Portfolio tracking
- Multi-agent orchestration

# 8. Architecture Decision Records

## ADR-001 Frontend
Choice: React + Next.js

Reasons:
1. Mature frontend ecosystem.
2. Excellent for interactive multi-page web applications.
3. High industry adoption and easy cloud deployment.

## ADR-002 Backend
Choice: FastAPI

Reasons:
1. Natural integration with Python AI ecosystem.
2. Excellent support for async and streaming.
3. Automatic API documentation and fast development.

## ADR-003 Authentication
Choice: Supabase Auth

Reasons:
1. Avoid building authentication from scratch.
2. Easy Google Login integration.
3. Integrates naturally with PostgreSQL.

## ADR-004 Database
Choice: PostgreSQL + pgvector

Reasons:
1. Excellent for relational product data.
2. Supports vector search for RAG.
3. Avoids maintaining a separate vector database.

## ADR-005 Inference
Phase 1: Ollama
Phase 2: vLLM

Reasons:
1. Ollama accelerates MVP development.
2. Easy quantization experiments.
3. vLLM provides better throughput and scalability.

# 9. Technology Stack

Frontend:
- Next.js (App Router)
- React
- TypeScript
- TailwindCSS
- shadcn/ui
- TanStack Query
- Zod
- Recharts

Backend:
- FastAPI
- SQLAlchemy
- Alembic
- Pydantic
- httpx

Database:
- PostgreSQL
- pgvector

Authentication:
- Supabase Auth

LLM:
- Ollama
- vLLM (future)

Infrastructure:
- Docker Compose
- GitHub
- Vercel
- Cloud Backend
- GPU VM

# 10. High-Level Architecture

Next.js Frontend
        ↓
FastAPI Backend
        ↓
 ┌────────────┬────────────┐
 ↓            ↓
Supabase   GPU Inference Service
(Postgres) (Ollama → vLLM)

# 11. Cloud Deployment Requirement

The final product must be deployable to the cloud.

Architecture:

Vercel
↓
FastAPI Backend
↓
Supabase PostgreSQL + pgvector
↓
Remote GPU Inference Service

Requirements:
- Do NOT assume Ollama runs locally.
- Model endpoint must be configurable.
- Use environment variables.
- Backend should be stateless whenever possible.

# 12. Database Tables

- users
- learning_profiles
- conversations
- messages
- topics
- user_topic_progress
- quizzes
- quiz_attempts
- documents
- document_chunks

Use UUID primary keys.

# 13. Backend Layers

API
↓
Service
↓
Repository
↓
Database

API
↓
LLM Provider
↓
Remote Model Service

Business logic must NOT be placed inside route handlers.

# 14. LLM Provider Interface

Implement:

- OllamaProvider
- OpenAICompatibleProvider
- MockProvider

Future:
- VLLMProvider

Business logic should never directly depend on Ollama APIs.

# 15. Repository Structure

finmentor/
├── frontend/
├── backend/
├── knowledge/
├── docs/
├── docker-compose.yml
├── README.md
└── FINMENTOR_PRD.md

# 16. Four Week Development Plan

Week 1
- Chat UI
- FastAPI
- Remote Ollama
- Streaming

Week 2
- Auth
- Database
- Conversations
- Onboarding

Week 3
- RAG
- Quiz
- Dashboard

Week 4
- Deployment
- Benchmark
- Testing
- Documentation
- Demo polishing

# 17. Definition of Done

1. User can log in.
2. User can chat with AI.
3. Responses are personalized.
4. RAG works.
5. Quiz works.
6. Learning progress works.
7. Dashboard works.
8. Cloud deployment works.
9. Remote GPU inference works.
10. Demo works end-to-end.

# 18. Coding Agent Instructions

1. Prioritize P0 features.
2. Keep architecture simple.
3. Prefer explicit code over abstractions.
4. Do not introduce microservices.
5. Keep LLM integration behind provider abstraction.
6. Use environment variables.
7. Add tests for important business logic.
8. Prefer stable demo over feature count.
9. Document architectural decisions.
10. Avoid adding features not requested by this document.
