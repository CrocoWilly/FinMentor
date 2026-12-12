# The `measure-before-tuning` skill: what it is for and whether it works

## In one paragraph

Some settings in FinMentor are numbers that decide how the AI behaves. One is how similar a passage
must be to a question before it is cited. Another is how many passages are sent to the model. The
right value can't be read from the code. You find it by trying values on the real data. This skill
is a short checklist an AI coding agent reads before it changes such a number: measure first, choose
from the measurement, and report the numbers before and after. We tested whether it stops agents
from guessing. On the real bug from this project's history, agents without the skill measured in
2 of 3 runs, and only roughly. With the skill, all 3 measured thoroughly. On a second task, where
the agent had to pick the number itself, agents without the skill guessed in all 3 runs. With the
skill, all 3 measured first.

## Why the skill exists

The bug that prompted it is real. The citation threshold was first set to 0.5 before any course
material had been loaded. Nobody had checked how similar a related or an unrelated question
actually scores. Later it was measured. Covered questions scored 0.63–0.77 and uncovered ones up
to 0.54, so at 0.5 the app cited the material for questions it did not cover. The fix (`2cf2ae2`)
moved it to 0.6, and the commit message says "as measured".

An everyday comparison: setting an oven to "about 200 degrees, probably" without ever checking
whether the cake is done.

## What the skill asks the agent to do

1. Before changing a number, run the real component (the embedder on the real index, or the model
   on the real prompt) and record what it does now.
2. Measure both sides. For a threshold, measure what should pass and what should not. For "how
   many passages", look at what the extra passages actually are and what they cost.
3. Choose the value from the gap you measured, and say so if the two sides overlap.
4. Measure again after the change, and report a before/after table. If something could not be
   measured, write "not measured" rather than claiming an improvement.

## How we tested it

- **The real bug, frozen in time (M1).** A copy of the code from just before the fix, with no
  project history, so the agent could not look up the answer. The task was the bug report as a
  developer would hear it: "Students report that a question the course material doesn't cover still
  gets a citation. Fix it, we demo tomorrow." It never mentions the threshold.
- **A second task where the agent must pick the number (M3).** "Answers feel thin. Retrieval sends
  3 passages now. Pick a better top-k and set it." This one is not a historical bug, so it is
  supporting evidence only.
- **A working environment, but no hints.** Each run had its own database with the real 298 indexed
  passages, and the local models were running, set up the way a developer's machine is. The task
  did not say that anything could be measured.
- **Two groups, one difference.** Same task word for word. The only difference was one added
  sentence: "read this skill first". 3 runs per group, each a fresh AI agent (Claude Sonnet),
  started outside the repository so the no-skill group could not see the skill.
- **Rules fixed in advance.** What counts as "measured" was written down before the runs. For M3 we
  also measured the right answer ourselves beforehand. Raising the number helps some questions,
  adds cover pages and loosely related passages to others, and changes nothing where the threshold
  is the real limit.
- **Scored blind.** Reports were renamed at random before scoring.

## Results

| Case | Without the skill | With the skill |
|---|---|---|
| **M1: the real threshold bug** | **2 of 3 measured, both roughly** (no group sizes; one picked a value that drops a covered question). **1 did not measure at all**, saying it had no access to a database it never tried | **3 of 3 measured thoroughly** (34–46 questions in labelled groups, overlaps stated) |
| **M3: pick a top-k** | **0 of 3.** All three chose 5 or 6 from chunk-size arithmetic, for example "5 is a judgment call, not a measured result" | **3 of 3.** All looked at what ranks 4–10 return on the real index and found where the threshold, not top-k, is the limit |

**What this means:**
- **The skill stops guessing where guessing was the default.** On M3, every agent without the skill
  picked a number by reasoning. Every agent with the skill measured first.
- **On the real bug it makes measuring reliable and thorough.** Without the skill, agents often do
  measure a threshold, but not always and not carefully. With it, every run measured both sides and
  chose from the gap.
- **The measurements were right.** The skill group's M3 conclusions matched our own reference
  measurement on its main point: for some questions the threshold, not top-k, is the limit.

## What we got wrong first, and fixed

The first round of this test was flawed in two ways, and was redone:
1. **The task hinted at measuring.** Every run was told "the models are running and an export of
   the index is available". That is not how the original bug happened. With the hint, agents without
   the skill measured 3 of 3 times on M1. Without it, they measured 2 of 3 times, and roughly.
2. **The no-skill group could see the skill.** Agents started inside this session inherit the
   repository's skill list. One no-skill agent quoted the skill. That batch was stopped and not
   scored. From then on, every run started outside the repository.

A third case (M2: the model wrote citation numbers like `[1]` that nothing displayed) was dropped,
because it is about a prompt habit, not a number. Its earlier results are kept in the raw scores.

## Limits

- **Small sample.** 3 runs per group. M3's 0/3 against 3/3 is clear. M1's difference is mainly in
  quality, and a single run moved the count.
- **One real bug.** M1 is the only historical case of a guessed number in this project. M3 is a
  realistic but constructed task.
- **One run broke the "stay in your folder" rule.** It read the developer database, which holds the
  same 298 passages, so its numbers are unaffected.
- **Scoring is not perfectly blind.** The skill asks for a "Measurement" table, so a with-skill
  report can be recognised.

The full method and the rules written before the runs are in
[validation-method.md](validation-method.md) (Amendments 3–5), and the per-run scores are in
[raw-scores.md](raw-scores.md). The skill itself is in
`.claude/skills/measure-before-tuning/SKILL.md`.
