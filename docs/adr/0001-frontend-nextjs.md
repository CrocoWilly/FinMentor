# ADR-0001: Frontend — Next.js + React

- Status: Accepted
- Date: 2026-07-23

## Context

FinMentor is an interactive multi-page web app: authentication, a streaming chat
interface, a dashboard with charts, and quiz flows. It must deploy to the cloud
cheaply and be understandable to interviewers as a mainstream, employable stack.
The maintainer is a beginner, so ecosystem maturity and the availability of learning
material carry real weight.

## Decision

Next.js (App Router) with React and TypeScript, styled with TailwindCSS + shadcn/ui,
server state via TanStack Query, validation with Zod, charts with Recharts.

## Alternatives considered

- **Plain React SPA (Vite)** — simpler to reason about, but we would hand-roll
  routing, data fetching, and deployment. Next.js gives file-based routing and a
  first-class Vercel deployment path for free.
- **SvelteKit / Vue** — smaller bundle, pleasant DX, but a thinner hiring market and
  fewer answers when a beginner gets stuck. Portfolio signal favours React.
- **Server-rendered templates (Jinja from FastAPI)** — one fewer service, but a
  streaming token-by-token chat UI with optimistic updates is painful without a
  reactive client framework.

## Consequences

- Frontend and backend are separate deployables (Vercel + a backend host), so CORS
  and auth-token flow must be handled explicitly — see ADR-0003.
- The SSE chat client cannot use the browser's native `EventSource` (GET-only); it
  uses `fetch` + `ReadableStream`. This is a known cost of the streaming design, not
  of this choice specifically.
- App Router is comparatively new; some library docs still assume the Pages Router.
  Accepted for the routing and server-component benefits.
- Revisit only if the frontend stays trivial enough that a SPA would remove a
  deployable — not expected given the dashboard and streaming requirements.
