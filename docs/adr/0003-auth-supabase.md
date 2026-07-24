# ADR-0003: Authentication — Supabase Auth

- Status: Accepted
- Date: 2026-07-23

## Context

Users need Google and email login, protected routes, and a stable user identity to own
their conversations and progress. Building authentication from scratch (password
hashing, session management, OAuth flows, email verification) is high-risk,
security-sensitive, and off the critical path for a four-week MVP. We already choose
PostgreSQL (ADR-0004), and Supabase provides Postgres plus a managed auth layer over it.

## Decision

Supabase Auth issues access tokens on the frontend. The backend verifies the token on
each request and derives `current_user_id` from it. `users.id` equals the Supabase Auth
user id.

## Alternatives considered

- **Roll our own auth** — full control, but reinvents a solved, dangerous problem and
  burns time we do not have. Rejected on risk and cost.
- **Auth0 / Clerk** — polished, but adds a third-party identity vendor separate from the
  database, more integration surface, and another dashboard. Supabase co-locates auth
  with the Postgres we already run.
- **NextAuth in the frontend only** — keeps auth in Next.js, but our security boundary
  is the FastAPI backend; the backend still needs to verify identity independently, so
  a frontend-only solution does not remove backend token verification.

## Consequences

- The backend is a resource server: it trusts nothing from the client except a verified
  token, and never accepts a client-supplied `user_id` for user-owned writes.
- A `users` row is created by backend upsert on first authenticated request (not a DB
  trigger), keeping identity provisioning testable and inside the migration/code path.
- We deliberately do **not** use Supabase Row-Level Security; ownership is enforced in
  the service layer instead (see ADR-0010). This trades a Supabase feature for a single,
  testable enforcement point.
- Vendor coupling to Supabase for identity; mitigated because it is standard JWT
  verification and the `users` table is ours.
