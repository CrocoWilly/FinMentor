# ADR-0010: Ownership enforced in the service layer, not RLS

- Status: Accepted
- Date: 2026-07-23

## Context

Every user-owned resource (conversations, messages, progress, quiz attempts) must be
accessible only to its owner. We use Supabase (ADR-0003), whose headline feature is
Row-Level Security (RLS) — authorization rules enforced by Postgres itself. We must decide
where the authorization boundary lives: in the database (RLS) or in application code.

## Decision

The database is reached **only** through the backend, which connects as a single
privileged role. Ownership is enforced in the **service/repository layer**: every query
for a user-owned resource is scoped by `current_user_id` (derived from the verified
token), and writes never accept a client-supplied `user_id`. Supabase RLS is **not** used.

## Alternatives considered

- **Supabase RLS** — authorization at the data layer, defence-in-depth, and it would let a
  client talk to the database directly. But it splits authorization logic across SQL
  policies and application code (harder to reason about and to test), couples us more
  tightly to Supabase, and fits a client-direct-to-DB architecture we are not using — our
  boundary is the FastAPI backend. Rejected for a single, testable enforcement point.
- **Both RLS and service-layer checks** — maximal safety, but doubles the places a rule
  can live and drift out of sync, for a benefit we do not need given no client touches the
  DB directly. Rejected as premature.

## Consequences

- One enforcement point, testable with ordinary backend tests (the ownership tests in
  API_SPEC §13 and DATABASE_SCHEMA §20) — no need to test SQL policies separately.
- The backend connects with a role that can see all rows, so **a missing `WHERE user_id =`
  scope is a data leak**. This is the accepted risk of the decision; it is mitigated by
  centralising all access in the repository layer and testing ownership explicitly, so the
  scope is applied in exactly one place per resource, not scattered across handlers.
- Weaker defence-in-depth than RLS: an app-layer bug is not caught by a second DB-layer
  net. Revisit if we ever expose the database to clients directly, at which point RLS
  becomes necessary rather than redundant.
