# SYSTEM_ARCHITECTURE.md

> **Status: baseline specification, frozen 2026-07-22.** Written before any code existed
> and not updated since. It is kept as the original design record, not as a description of
> the current system. Where this file disagrees with
> `docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md` (the MVP design doc), **the
> design doc wins** — see `CLAUDE.md`. Per-epic convergence lives in
> `docs/superpowers/specs/`, and individual decisions in `docs/adr/`.
>
> Superseded in full by design §3 (architecture and environment) and §4 (provider
> abstractions). Most importantly, this file shows a single LLM provider layer; ADR-0007
> added a **separate, independently configured `EmbeddingProvider`**, so that a GPU-host
> outage cannot take retrieval and generation down together. Read the design doc instead.

# FinMentor System Architecture

## System Context

Student
↓
FinMentor Web App
↓
AI Financial Mentor

## High-Level Architecture

Next.js Frontend
    ↓ HTTPS/SSE
FastAPI Backend
    ├── Conversation Service
    ├── Retrieval Service
    ├── Quiz Service
    ├── Learning Service
    └── LLM Provider Layer
            ↓
      Remote GPU Inference Service
      (Ollama → vLLM)

FastAPI Backend
    ↓
Supabase PostgreSQL + pgvector

## Major Components

### Frontend
- Authentication
- Chat UI
- Dashboard
- Quiz UI
- Learning Progress

### Backend
- API Layer
- Business Services
- Repository Layer
- LLM Provider Abstraction

### Data Layer
- PostgreSQL
- pgvector
- Curated financial materials

### Inference Layer
- Ollama (Phase 1)
- vLLM (Phase 2)

## Chat Flow

User Question
→ Retrieve User Profile
→ Retrieve Relevant Materials
→ Build Prompt
→ Call LLM Provider
→ Stream Response
→ Save Messages
→ Update Learning Progress

## Quiz Flow

User Clicks Quiz
→ Generate Quiz
→ Submit Answer
→ Grade Answer
→ Save Attempt
→ Update Topic Progress

## RAG Flow

Question
→ Embedding
→ pgvector Search
→ Top-K Chunks
→ Prompt Builder
→ LLM

## Authentication Flow

Next.js
→ Supabase Auth
→ Access Token
→ FastAPI
→ Verify Token
→ User Context

## Deployment

Frontend:
- Vercel

Backend:
- AWS EC2 / Railway / Render

Database:
- Supabase PostgreSQL + pgvector

Inference:
- GPU VM
- Ollama
- vLLM

## Architecture Principles

1. Modular monolith.
2. Stateless backend.
3. Provider abstraction.
4. Cloud deployable.
5. Avoid unnecessary services.
