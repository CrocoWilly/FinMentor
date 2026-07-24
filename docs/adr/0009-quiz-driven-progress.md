# ADR-0009: Learning progress is quiz-driven

- Status: Accepted
- Date: 2026-07-23

## Context

The dashboard and the next-topic recommendation both depend on a per-topic mastery signal
and status (`not_started`/`learning`/`understood`/`needs_review`). The baseline left the
formula and thresholds blank, so these features were unimplementable. The signal must be
explainable to students (they should know how to reach "understood") and resistant to
gaming, and it must be derivable from events the system already stores.

## Decision

Progress is **quiz-driven**. Chat does not change status — it only increments
`interaction_count` and `last_interaction_at`. State transitions and score:

```
not_started  --first chat or quiz--> learning
learning     --2 consecutive correct--> understood
understood   --any wrong answer--> needs_review
needs_review --2 consecutive correct--> understood

mastery_score = (correct_attempt_count / quiz_attempt_count)
              × min(1, quiz_attempt_count / 3)
```

Only a quiz's **first** attempt counts toward progress; later attempts are still stored in
`quiz_attempts` (full history) but do not affect status or score.

## Alternatives considered

- **Chat + quiz blend** (e.g. `0.3 × interaction saturation + 0.7 × quiz accuracy`) —
  closer to "real" learning, but a student can inflate mastery just by asking more
  questions, and it is hard to explain. Rejected on gameability and opacity.
- **Quiz-driven + time decay** (revert to `needs_review` after N idle days) — good for
  driving review reminders, but adds a time dimension and a scheduler for marginal MVP
  value. `needs_review` is reserved for wrong answers instead. Revisit if review reminders
  become a core feature.
- **Count every attempt equally** — simplest, but lets a student see the answer then
  re-answer to farm "consecutive correct". Rejected; hence first-attempt-only scoring.

## Consequences

- The rule is one sentence to a student: "accuracy × amount of practice." Two correct →
  0.67; three correct → 1.0.
- Requires `consecutive_correct_count` on `user_topic_progress` and an
  `INDEX(user_id, quiz_id)` to decide first-attempt.
- Because quizzes come only from the curated bank (not per-user LLM generation), quiz
  ownership is moot — any user may answer any bank question, and no `user_id` on `quizzes`
  is needed.
- These are the exact rules covered by the test-first requirement in CLAUDE.md.
