# SYSTEM_ARCHITECTURE.md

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
