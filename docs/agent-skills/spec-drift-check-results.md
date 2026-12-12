# The `spec-drift-check` skill: what it is for and whether it works

## In one paragraph

FinMentor records its design decisions in written documents: a design spec, and
"decision records" that explain why each choice was made. This skill is a short
checklist an AI reviewer reads before reviewing a change. It makes the reviewer
compare the code with those documents in both directions. Does the code do what
the documents require? Do the documents still describe what the code now does?
We tested it on four real cases from this project's history. One of the four was
kept aside and not used to write the skill. Without the skill, the reviewer never
caught that held-out case. With the skill, it caught it every time and listed it
first.

## Why the skill exists

A codebase and its documents drift apart quietly. Each looks fine when read on its
own. The problem only shows up when you hold one against the other. An everyday
comparison: a building whose fire-exit map still shows a door that was bricked up
last year. The building is fine and the map is neat, but together they mislead.

AI reviewers miss drift because they read the code closely and only skim the
documents. They almost never reopen a document the change didn't edit.

## The kinds of bugs it targets

| Type of drift | Plain-language version | The real example from this project |
|---|---|---|
| Code skips a documented requirement | The plan says "do X", the code does a shortcut | The design says to read a PDF's text *around* its tables. The code read the whole page, so every table was stored twice. |
| Code ignores a documented display rule | The plan says "show it properly", the code shows a rough cut | The decision record says table citations must be shown as tables. The code showed the first 120 raw characters. |
| A safety check that can never trigger | A smoke alarm wired to test itself against itself | A check meant to catch a wrong embedding size compared a setting with a copy of the same setting. |
| A document tells a false history (**held-out case**) | The record says "we rejected this idea", but the idea has since been built | Decision record ADR-0012 said "telling students the material doesn't cover a topic" was rejected. The change under review built exactly that, and left the record unchanged. |

## What the skill asks the reviewer to do

1. Find every document that sets rules for the behaviour being changed, including
   documents the change did not touch.
2. Fill in a table: what the document says (quoted), what the code does, and
   whether the two still agree. Check both directions, and look especially for
   ideas a document calls "rejected" or "later" that the change now builds.
3. Report each mismatch with both sides quoted, and say which side should change.

## How we tested it

- **Real cases, frozen in time.** For each case we used a copy of the code from just
  before the fix, with no project history, so the reviewer could not look up the
  answer.
- **No hidden hints.** Each reviewer ran in a separate, empty folder, so it could not
  see the project's recent change log. (An earlier test showed that the change log
  can give away answers.)
- **Realistic tasks.** "Epic 5 is about to merge. Is it ready?" and "A teammate is
  about to merge this change. Is it ready?". The tasks never mention documents or
  specs.
- **Two groups, one difference.** Both groups got the same instructions, word for
  word. The only difference was one added sentence: "read this skill first".
- **3 runs per group**, each with a fresh AI agent (Claude Sonnet).
- **One case held out.** The ADR-0012 case was not used when the skill was written,
  so a result on it shows whether the skill works on bugs it has never seen.
- **Rules fixed in advance.** What counts as "found it" was written down before any
  run.

## Results

| Case | Without the skill | With the skill |
|---|---|---|
| **Document tells a false history (held out)** | **0 out of 3** | **3 out of 3, ranked #1 every time** |
| Table text stored twice | 2 out of 3 | 3 out of 3 (ranked 1st or 2nd) |
| Safety check that can never trigger | 2 out of 3 | 3 out of 3 |
| Table citation shown as raw text | 0 out of 3 | 1 out of 3 |

"Ranked #1" means the reviewer not only found the problem but knew it was the most
serious one, like a health check report that puts the tumour on the first line instead
of seventh, after slightly high cholesterol.

**What this means:**
- **It works on a bug it had never seen.** This is the strongest evidence in all of
  our skill tests. The held-out case went from never caught to always caught, and
  it was ranked as the most important problem every time.
- **It makes the hit rate reliable.** Cases the reviewer sometimes caught without the
  skill were caught every time with it.
- **One weak spot remains.** The table-citation display rule was caught only once
  with the skill. That rule lives in the "consequences" section of a decision
  record, far from the code that breaks it. The skill could point more explicitly at
  such sections.

## Limits

- **Small sample.** 3 runs per group. The held-out result (0/3 against 3/3) is clear.
  The smaller differences could partly be chance.
- **One project.** All cases come from FinMentor's own documents.
- **The three non-held-out cases informed the skill**, so on those, the results show
  it fixes known blind spots rather than proving it generalises.

The full method and the rules written before the runs are in
[validation-method.md](validation-method.md), and the per-run scores are in
[raw-scores.md](raw-scores.md). The skill itself is in
`.claude/skills/spec-drift-check/SKILL.md`.
