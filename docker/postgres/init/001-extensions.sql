-- Enable pgvector in the application database.
-- The pgvector/pgvector image ships the extension binaries; each database must still
-- enable it once. This script runs automatically on first cluster initialisation
-- (when the data volume is empty). Idempotent, so re-running is harmless.
CREATE EXTENSION IF NOT EXISTS vector;

-- gen_random_uuid() for UUID primary keys (pgcrypto). Postgres 16 also exposes it via
-- the built-in core, but enabling pgcrypto keeps UUID generation available regardless.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
