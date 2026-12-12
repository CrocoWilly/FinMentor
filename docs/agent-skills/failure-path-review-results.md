# The `failure-path-review` skill: what it is for and whether it works

## In one paragraph

FinMentor uses AI agents to review code before it is merged. This skill is a short
checklist that the reviewing agent reads first. It makes the agent ask one question
it usually skips: **"If this step breaks halfway, what is left behind, and what
happens when the user tries again?"** We tested it on three real bugs from this
project's history. Without the skill, an AI reviewer missed one of them every
time and ranked another low in its list. With the skill, it found all three every
time, and both of those bugs moved to the top of its list.

## Why the skill exists

Code is usually checked by asking "does it work when everything goes right?"
Most of the bugs this project shipped had a different cause. Something failed
part-way through, such as a network call or a server crash, or the user pressed
"send" twice. What was left behind was wrong.

An everyday comparison: a bank transfer that takes the money out of one account,
crashes, and never puts it into the other. Each step works on its own. The bug is
in the gap between them.

AI reviewers miss these bugs for two reasons. They read one part of the system at
a time, and in a large change they read the server code and stop before the app
the user actually touches.

## The kinds of bugs it targets

| Type of bug | Plain-language version | The real example from this project |
|---|---|---|
| Destroy before rebuild | Throwing away the old copy before the new one is ready | Rebuilding the course-material search index deleted the old index first. If the rebuild failed, students' questions had no course material to draw on. |
| Lost input | Something fails before the user's input is saved | If the search step failed in an unexpected way, the whole chat message failed and the student's question was never saved. |
| Retry not recognised | "Try again" looks like a brand-new request | The app gave each send attempt a new ID, so the server could not tell a resend from a new question. |
| Half-saved changes | Two related records saved separately, so one can be saved without the other | Tested on a deliberately broken quiz feature (see "Limits"). |

## What the skill asks the reviewer to do

1. List every action that changes saved data, such as sending a message or
   rebuilding the index. Trace each one from the user's screen all the way to the
   database.
2. For every step, fill in a table: if it fails here, what is already saved? What
   does the user see? If they try again, does the system know it is the same
   request?
3. Report problems in order of what is lost: lost user data first, then
   inconsistent data, then everything else.

## How we tested it

- **Real bugs, frozen in time.** For each of the three historical bugs, we took a
  copy of the code from just before the fix. The copy had no history, so the
  reviewer could not look up the answer.
- **Realistic task.** The reviewer was asked to review a whole feature before it
  was merged. That is how these bugs slipped through originally. The task never
  hinted at the bug.
- **Two groups, one difference.** Both groups got the same instructions, word for
  word. The only difference was one added sentence: "read this skill first".
- **Repeated runs.** Each group ran 3 times on each feature. Every run was a fresh
  AI agent (Claude Sonnet) with no memory of earlier runs.
- **Rules fixed in advance.** What counts as "found the bug" was written down
  before any run. A reviewer that only named the right file did not count. It had
  to explain how the bug happens.

## Results

| Bug | Without the skill | With the skill |
|---|---|---|
| Retry not recognised | **Missed 3 out of 3 times.** The reviewer never opened the app's code. | **Found 3 out of 3 times**, ranked #1 every time |
| Destroy before rebuild | Found 3 out of 3, but ranked **5th to 7th** in the list | Found 3 out of 3, ranked **#1 every time** |
| Lost input | Found 3 out of 3, ranked 1st or 2nd | Found 3 out of 3, ranked 2nd or 3rd |

"Ranked #1" means the reviewer not only found the problem but knew it was the most
serious one, like a health check report that puts the tumour on the first line instead
of seventh, after slightly high cholesterol.

**What this means:**
- **A blind spot was closed.** Without the skill, the reviewer never looked at the
  app side of the system. With it, the reviewer checked there every time.
- **The worst bugs came first.** A data-loss bug ranked 6th in a list of 13 is
  easy to skip in a real review. The skill moved it to the top.
- **The reports were shorter.** With the skill, reports listed 6 to 9 problems
  instead of 6 to 13.
- **No false alarms.** In one copy of the code, the retry bug had already been
  fixed. All three reviewers using the skill correctly said that part was fine.

## Limits

- **Proven on known bugs only.** The "retry not recognised" bug was one of the
  examples used to write the skill. These results show that the skill fixes the
  blind spot it was written for. They do not yet prove that it catches new bugs of
  the same kind. We planned a test on bugs the skill had never seen. The one
  prepared, a deliberately broken quiz feature, turned out to be too easy:
  reviewers found it with or without the skill.
- **Small sample.** There were 3 runs per group. The gap on the first two bugs is
  large and clear. The small change on the third bug is within normal variation.
- **Narrow reviews don't need it.** When the reviewer was pointed straight at the
  two or three files that held each bug, it found every bug without the skill
  (12 out of 12). The skill matters when the review is large, which is how real
  reviews usually are.

The full method and the rules written before the runs are in
[validation-method.md](validation-method.md). The skill itself is in
`.claude/skills/failure-path-review/SKILL.md`.
