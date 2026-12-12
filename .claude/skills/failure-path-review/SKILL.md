---
name: failure-path-review
description: Use when reviewing a branch, PR or diff before merge that writes to a database, calls an external service (LLM, embeddings, HTTP), streams a response, or can be retried by a client — especially when the change spans frontend and backend, or the review scope is a whole feature or epic rather than a few named files.
---

# Failure-Path Review

## Overview

Happy-path review asks "does it work?". Most shipped bugs in write paths are about
something else: **what is left behind when a step fails, and what happens when the
client tries again.** Reviewers miss these because they read one layer at a time,
and in a large diff they read the backend and stop.

**Core principle:** trace every write path end to end, from the user's action in the
client to the last commit, and fill in the failure table for every step. A failure
path you did not write down is a failure path you did not review.

## Step 1: List the write paths

From the diff, list every user action or job that changes stored state, such as
"send a message", "submit an answer", "re-run ingestion". For each, write the full
chain, **starting in the client when there is one**:

```
client event handler -> request builder -> HTTP route -> service -> repository/DB
                                                       -> external calls (LLM, embedder, HTTP)
```

If the diff touches frontend files, the client end of each chain is REQUIRED. Open
those files and find where the request body and its id or idempotency key are built.

## Step 2: Fill the failure table (REQUIRED, one per write path)

| Step | If it fails or is interrupted here… | What is already committed? | What does the user see? | On retry, is it recognised as the same operation? |
|---|---|---|---|---|

Rules for filling it in:

- **"Fails" includes every exception type**, not only the one the code catches.
  Ask what the `except` does *not* catch: parse errors, DB errors, timeouts,
  cancellation (`CancelledError` is a `BaseException`).
- **"Committed" means across commit boundaries.** Two `commit()` calls in one
  operation mean a crash between them leaves half the change. Destructive steps
  (delete, clear, overwrite) committed before their replacement exists mean a
  later failure leaves nothing.
- **"Same operation on retry"** needs the id to be created **once per user intent**
  and reused on every resend. An id minted inside the send/request function is new
  on every attempt, so the server's idempotency check can never fire. Check where
  the id is created, not only that the server checks it.
- Ordering matters: is the user's input persisted **before** the step most likely
  to fail (external call), or is it lost with that step?

## Step 3: Rank by what is lost

Report findings in this order, ahead of style, naming, performance and scope notes:

1. User data lost or never saved (input dropped, index emptied).
2. Stored state left inconsistent (half-committed, duplicated by a retry).
3. A degradable failure that instead fails the whole request.
4. Everything else.

Each failure-path finding states: the step, the failure, what is left in storage,
and what the retry does.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Reviewing only the backend of a full-stack change | The client end of each chain is required in Step 1 |
| Checking that the server has an idempotency check | Also check the client reuses the same key across resends |
| "Errors are caught" because one `except` exists | List the exception types that escape it |
| Listing a destroy-then-rebuild bug at rank 7 | Data-loss findings go first (Step 3) |
