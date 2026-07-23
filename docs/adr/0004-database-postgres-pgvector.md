# ADR-0004: Database — PostgreSQL + pgvector

- Status: Accepted
- Date: 2026-07-23

## Context

FinMentor has two data shapes: relational product data (users, conversations, messages,
quizzes, progress) and vector data for RAG (document chunk embeddings for similarity
search). We want strong relational integrity and vector search without operating two
separate data stores in a four-week solo project.

## Decision

PostgreSQL as the single database, with the pgvector extension for embedding storage and
similarity search. UUID primary keys; `TIMESTAMPTZ` stored in UTC; constraints enforced
in the database, not only in the application.

## Alternatives considered

- **Postgres + a dedicated vector DB (Pinecone / Weaviate / Qdrant)** — higher vector
  performance ceiling, but introduces a second datastore, dual writes, and a
  consistency problem between relational rows and their vectors. Rejected: the operational
  and correctness cost is not justified at MVP corpus size.
- **SQLite** — zero-ops and fine for tests-in-theory, but no first-class vector search
  and it lacks Postgres-specific features (partial indexes, `TIMESTAMPTZ`, rich
  constraints) the schema depends on. Rejected even for the test DB.
- **A document store (MongoDB)** — flexible, but our data is strongly relational
  (ownership, foreign keys, cascades) and would lose integrity guarantees we want.

## Consequences

- One backup, one connection story, one mental model. Vectors live next to the rows they
  describe, so retrieval can join chunk → page → document trivially.
- The embedding column dimension is fixed in DDL (`VECTOR(1024)`, see ADR-0007), so an
  embedding-model change is a migration, not a config toggle.
- Vector search is exact (brute-force) for the MVP; an HNSW/IVFFlat index is added only
  when corpus size justifies it. Revisit if chunk count grows past what exact search
  serves within the latency budget.
- Supabase's low direct-connection limit forces pooled connections (Supavisor transaction
  mode), which disables prepared statements — a known SQLAlchemy configuration cost.
