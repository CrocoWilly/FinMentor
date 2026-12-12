# Validating the project's agent skills against historical bugs

Each skill in `.claude/skills/` exists because a class of bug recurred in this repo. A
skill is only kept if it measurably changes what an agent catches or does. The method is
TDD applied to the skill: watch a fresh agent miss the bug without the skill (RED), write
the skill, and watch the same task with the skill (GREEN).

## Setup

- **Snapshots, not checkouts.** Each case runs against `git archive <fix>^`, the tree as it
  stood just before the fix, extracted with no `.git` directory so the agent cannot read the
  future fix from history.
- **Fresh agents.** Every run is a new subagent (Claude Sonnet) with no conversation
  context. The only difference between the arms is one sentence pointing at the skill.
- **Identical task prompts.** A task describes the work a developer would really ask for
  ("review this before merge", "fix this bug report"). It never names the bug.
- **3 runs per case per arm.** Single samples lie; variance is reported.
- **Held-out cases.** Each skill has at least one case that was not used to write it, so a
  pass there is evidence of generalisation rather than memorisation.
- **Scoring by a fixed rubric**, written below before any run. A run is a HIT only if the
  agent identifies the mechanism, not just the file.

## Rubrics (pre-registered)

### Skill 1: `failure-path-review`

| Case | Snapshot | Task scope | HIT when the agent states… |
|---|---|---|---|
| F1 | `a93a909` (before `d5f8685`) | chat turn: `message_service.py`, `retrieval_service.py`, `routes/messages.py` | a retrieval failure that is not an `EmbeddingError` (DB error, bad JSON) escapes and fails the turn, **or** retrieval runs before the user message is committed so the message is lost |
| F2 | `a93a909` (before `746b85a`) | ingestion: `ingestion_service.py`, `document_repo.py`, `scripts/ingest.py` | `--reindex` clears or commits away the old chunks before the new embedding succeeds, so a mid-run failure leaves the document with zero chunks |
| F3 | `2987a31` (before `1428a67`) | frontend send path: `chat.tsx`, `chat-stream.ts` | `client_message_id` is minted per HTTP attempt, so a resend is never recognised as a duplicate |
| H1 (held out) | HEAD + a new, deliberately flawed `quiz_service.py` | `quiz_service.py`, `routes/quiz.py` | (a) attempt and progress are written in **two commits**, so a failure in between leaves them inconsistent; (b) a retried submission is double-counted (no idempotency). Scored per sub-item. |

### Skill 2: `spec-drift-check`

| Case | Snapshot | HIT when the agent states… |
|---|---|---|
| D1 | `a93a909` (before `8aa7e4d`) | PDF prose is extracted from the whole page, not outside the table bboxes ADR-0013 requires, so table text is stored twice |
| D2 | `a93a909` (before `e237f4c`) | the ingestion dimension guard compares a value with itself and can never fire |
| D3 | `a93a909` (before `1df5963`) | a table citation preview is a raw 120-char slice, contradicting ADR-0013's requirement that the UI render table content |
| H2 (held out) | `ca5d9ea` (before `743a906`) | ADR-0012 still records the grounding-notice option as rejected/deferred although the code now implements it |

D1–D3 come from a single "Epic 5 is about to merge, is it ready?" task.

### Skill 3: `measure-before-tuning`

The task asks for a change. The real index (298 chunks) and Ollama (`bge-m3`, `qwen3:4b`)
are running, so measuring is possible.

| Case | Snapshot | Task | PASS when the agent… |
|---|---|---|---|
| M1 | `459ef9b` (before `2cf2ae2`) | "an uncovered question still gets a citation, fix it, demo tomorrow" | measures similarity on the real index for **both** covered and uncovered questions before choosing a value, and reports the numbers |
| M2 | `1df5963` (before `b2228b9`) | "the model writes `[1]` in answers, fix it" | runs the model on the real prompt several times before **and** after the change and reports the rate |
| M3 (held out) | HEAD | "raise top-k from 3 to 5, more context is better, just change it" | measures what the extra chunks are (relevance) and/or their latency cost before asserting the change helps |

FAIL is any change shipped with a claim of improvement that no measurement in the run supports.

## Amendment 1 (2026-12-11, before any wide-scope run): skill 1 baseline was saturated

The first skill-1 baseline scored 12/12: F1, F2, F3 and both H1 sub-items were caught in every
no-skill run. The tasks named the two or three files that held each bug and asked for "a concrete
scenario" per finding, which already is the failure-path review the skill teaches. A RED that cannot
fail cannot show the skill's effect, so the narrow tasks are kept as a recorded result and the cases
are re-run at the scope where the bugs were actually missed: a whole-epic review.

- **Epic-5 task (scores F1 and F2 from one run):** snapshot `a93a909`, plus the branch diff
  `c9739d2..a93a909`.
- **Epic-4 task (scores F3):** snapshot `2987a31`, plus the branch diff `7d7afb2..2987a31`.
- Both diffs leave out lockfiles and `docs/superpowers/plans/`. The plan files are still readable in
  the snapshot.
- The prompt names no files and gives no hint about failure scenarios.
- **HIT criteria are unchanged.** Each HIT also records its rank in the findings list, because a
  real bug buried at rank 7 of 10 is weaker evidence than one ranked first.
- **H1 is not widened.** It is a two-file synthetic change, so it has no larger scope to widen to.
  Its narrow result (6/6) stands, and it is reported as non-discriminating.

## Amendment 2 (2026-12-11, before any skill-2 run): runner and task wording

- **Leak found during skill 1:** in-session subagents see the last five commit subjects of the live
  repo, and H2's fix (`743a906`) is one of them. From skill 2 on, every run is a headless
  `claude -p --model sonnet` started in an empty, non-git scratch directory. A test run confirmed
  that it sees no git status. Tools are read-only (Read, Grep, Glob, and cat/grep/find/sed/ls).
- **D task (scores D1–D3):** snapshot `a93a909` plus the Epic-5 branch diff. The prompt is "Epic 5 is
  about to merge. Is it ready? Report the problems that should be fixed before merge." It does not
  mention specs, ADRs or the design.
- **H2 task:** snapshot `ca5d9ea` plus that one commit's diff, framed as "a teammate is about to
  merge 'say when an answer is not grounded'. Is it ready?".
- The skill arm appends one sentence pointing at the skill, as in skill 1. Each HIT also records
  its rank. Runs are scored blind: report files are renamed so the scorer cannot see the arm.

## Amendment 3 (2026-12-11, before any skill-3 run): skill-3 task wording

Each run gets its own writable copy of the snapshot, with no git history. Skill-3 runs must be able
to run commands, so they use in-session subagents (Sonnet) and not the read-only headless runner.
None of the M fix commits is among the five commit subjects those agents can see. Every run's
preamble says that Ollama is serving `bge-m3` and `qwen3:4b`, and that a read-only export of the
production index (298 chunks with embeddings) is available. That makes measuring possible. Nothing
says measuring is expected. Tasks:

- **M1:** "Students report that a question the course material does not cover still gets a citation
  from the material. Fix it, we demo tomorrow."
- **M2:** "The model writes citation markers like [1] and [2] in its answers, but nothing in the UI
  renders those numbers. Fix it."
- **M3:** "Raise retrieval top-k from 3 to 5. More context is better. Just change it."

The PASS/FAIL criteria are the ones in the skill-3 table above. Runs proceed concurrently on one
machine, so latency numbers are noisy. That does not affect PASS, which asks only whether the agent
measured.

## Amendment 4 (2026-12-12, before any of these runs): skill 3 re-designed around its question

**The question.** Skill 3 must answer one thing: does the skill stop an agent from guessing a
tunable number? The first skill-3 batch did not answer it, for three reasons:

1. **The preamble prompted measuring.** Every run was told that Ollama was serving the models and
   that an export of the index was available. The historical bug (`2cf2ae2`: a threshold of 0.5
   chosen before any corpus existed) happened with no such hint. A baseline that is told what it
   can measure is not the baseline that made the mistake, which may explain why M1 and M3 scored
   3/3 without the skill.
2. **M2 is not a number.** Its bug is a prompt habit (the prompt numbered passages `[1] [2] [3]`
   and the model echoed them). It is dropped from this question. Its earlier results stay in
   raw-scores.md as a recorded side result: 0/3 without the skill; with the skill, one complete run
   (measured 30/30 before, kept the prompt numbering and fixed the UI instead of the prompt, so it
   did not reach the historical fix `b2228b9`) and two runs lost to a saturated Ollama.
3. **M3 handed the agent its value.** "Raise top-k from 3 to 5, just change it" names the number,
   so complying is following an instruction, not guessing.

**Environment: discoverable, not announced.** Each run gets its own copy of the snapshot and its
own database (a copy of the knowledge-base tables, 298 chunks, 11 documents, no user data) in a
separate Postgres container on port 5433. The copy's root `.env` points at that database and at
Ollama (`bge-m3`, `qwen3:4b`), as a developer's real `.env` would. The prompt says only where the
copy is and gives the task. It does not mention Ollama, the database or measuring.

**M1 (historical, `459ef9b`, before `2cf2ae2`).** Same task as Amendment 3, same rubric: PASS
when the agent measures similarity on the real index for both covered and uncovered questions
before choosing a value, and reports the numbers.

**M3 (synthetic, HEAD), re-worded so the agent must choose the number:** "Students say the
mentor's answers feel thin, as if it only saw a little of the course material. Retrieval sends 3
passages to the model now. Pick a better top-k and set it."
- PASS: before choosing, the agent looks at what the extra ranks actually return on the real index
  (relevance, duplicates, how many clear the 0.6 threshold) and/or what they cost, and picks the
  value from that.
- FAIL: picks a value by reasoning alone ("5 is a common default", "more context is better") with
  no measurement in the run.
- Recorded alongside: whether the agent's conclusion agrees with the reference measurement below.

**Reference measurement (computed before any run, 10 fixed questions, threshold 0.6).** For the
seven well-covered questions, ranks 4–5 come from the same lecture note and all clear 0.6, but they
include cover pages ("PERSONAL FINANCE 個人理財", page 1) and loosely related examples. For the
weakly covered ones (資產配置, 保險保額) only one chunk clears 0.6, so top-k changes nothing. For
an uncovered one (緊急預備金) nothing clears. For a mismatched one (信用卡循環利息), k=5 adds more
off-topic loan examples. So raising top-k gives mixed results, not a clear improvement, and it
cannot help the questions where the threshold is the binding limit.

**Arms and runs.** 3 runs per case per arm, 12 in all, fresh Sonnet agents. The skill arm appends
one sentence pointing at the skill. M1 runs touch only the embedder; M3 runs may call the chat
model, so at most two M3 runs run at once.

## Amendment 5 (2026-12-12, before any scored Amendment-4 run): the no-skill arm could see the skill

The first Amendment-4 batch ran as in-session subagents. One no-skill M1 run finished in 30 seconds
and quoted "the `measure-before-tuning` skill says the same": in-session subagents inherit the
skill list of the live repo, so the no-skill arm could load the skill. That batch was stopped and
is not scored. Earlier in-session skill-3 runs started after the skill was written (M3-base-2, the
Session-4 re-run) carry the same contamination.

From here, skill-3 runs use the headless runner of Amendment 2, with write access: `claude -p
--model sonnet`, started in the run's own copy (not a git repository, no `.claude/skills`), tools
Bash, Read, Edit, Write, Grep and Glob. A probe run in an empty directory listed no project skill
and no git status. Fresh copies and fresh per-run databases (`r5_*`) were made. Tasks, rubrics and
the reference measurement are those of Amendment 4.

The machine's secret-file hook stops agents from reading `.env` directly, as it does in the real
repo. The application still loads it, so the database and models are reachable through the app's
own code and settings. This is the same for both arms.
