# ADR-0011: Decoupled identity — no foreign key from `public.users` to `auth.users`

- Status: Accepted
- Date: 2026-07-27

## Context

Supabase Auth owns and migrates the `auth` schema, including `auth.users`. Our own
`public.users` row mirrors that identity (`public.users.id` equals the Supabase auth id,
provisioned by backend upsert per ADR-0003). The intuitive move is a foreign key from
`public.users.id` to `auth.users(id)` for referential integrity and cascade-on-delete.

But our test database is a plain Docker Postgres + pgvector (CLAUDE.md; the MVP design
doc's testing discipline), which has **no `auth` schema at all**. Alembic migrations must
apply identically to that test database and to the real Supabase database — "the
environment you test is the environment you ship." A cross-schema foreign key to
`auth.users` would make every migration fail to apply against the test database, breaking
local development and CI.

## Decision

`public.users.id` is a plain `UUID` primary key with **no foreign key to `auth.users`**.
The invariant "our user id equals the Supabase auth id" is enforced in code: the backend
derives the id from the verified token's `sub` claim and upserts the `users` row. Alembic
is configured to manage only the `public` schema and never touches `auth`.

## Alternatives considered

- **Hard cross-schema FK to `auth.users`** — strongest referential integrity, but the
  migration cannot apply against the auth-schema-less test database. Rejected: it breaks
  the "test DB == prod DB behavior" discipline and makes CI impossible to run offline.
- **Different schema between test and prod (FK only in prod)** — would let prod keep the
  FK, but then the thing we test is not the thing we deploy. Rejected: divergent schemas
  are the single worst testing anti-pattern.
- **A DB trigger on `auth.users` to provision `public.users`** — already rejected in
  ADR-0003 for being hard to test and version, and out of the migration/code path.

## Consequences

- Migrations are fully self-contained in `public`; they run byte-identically on the Docker
  test DB and on Supabase. CI needs no Supabase.
- This is consistent with the project's standing posture of not relying on Supabase's
  database-side features (no RLS per ADR-0010, no triggers per ADR-0003, and now no
  cross-schema FK). Identity and ownership are enforced at a single, testable code point.
- We give up database-level referential integrity between `public.users` and
  `auth.users`. Deleting a Supabase auth user does not cascade automatically; account
  deletion, if implemented later, must delete the `public.users` row in application code
  (its own `ON DELETE CASCADE` fan-out to profiles/conversations still holds).
- Interview framing: we take Supabase's hard, dangerous half (login, tokens) and decline
  the half that would hijack the architecture (RLS, triggers, cross-schema FKs), keeping a
  single enforcement point and offline-testable migrations.
