# ADR-0007: Embedding — BGE-M3, separately abstracted

- Status: Accepted
- Date: 2026-07-23

## Context

RAG retrieval depends on embedding both the corpus and each query into the same vector
space. The corpus is mostly Traditional-Chinese financial material that unavoidably mixes
English terms (ETF, S&P 500, Sharpe ratio). The pgvector column dimension is fixed at DDL
time, so the embedding model must be chosen before the first migration. The baseline docs
abstracted the LLM but said nothing about where embeddings come from, leaving Epic 5
unable to start.

## Decision

Use **BGE-M3** (1024-dimensional, `VECTOR(1024)`), served via the OpenAI-compatible
interface (local Ollama in dev, hosted or self-served later). Embedding access goes
through its own `EmbeddingProvider` abstraction, configured **independently** of the LLM
provider.

## Alternatives considered

- **`nomic-embed-text`** — a common default in Ollama RAG tutorials, but weak on Chinese
  retrieval. Rejected for the target language.
- **`bge-large-zh-v1.5`** — strong on pure Chinese, but the corpus is mixed-language;
  a Chinese-only model handles embedded English terms worse than the multilingual BGE-M3.
- **A hosted proprietary embedding (OpenAI `text-embedding-3`)** — good quality, but ties
  the index to a vendor and cannot run locally, breaking the "populate without cloud GPU"
  property from ADR-0006. Rejected.
- **Sharing one provider abstraction for LLM and embedding** — fewer classes, but couples
  their configuration, so one GPU host failure would take down retrieval *and* generation
  together. Rejected on fault-isolation grounds.

## Consequences

- BGE-M3 is ~560M params and runs on CPU (a few hundred ms/query), so retrieval can
  survive a GPU-host outage independently of generation.
- The 1024-dim column is committed in DDL; changing the embedding model means marking
  documents `outdated`, regenerating chunks/embeddings, and a migration — never a silent
  swap. Embedding model + version + dimension are recorded per document and per chunk.
- Using the same model across dev and production means the index built locally is valid
  in the cloud — no re-embedding on deploy.
