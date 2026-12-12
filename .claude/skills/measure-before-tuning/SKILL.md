---
name: measure-before-tuning
description: Use when asked to fix or change something whose outcome depends on a model or on retrieval - LLM output habits, a prompt, a similarity threshold, top-k, a timeout, a sampling setting, or any tunable number - or when a fix rests on an assumption about what the model does ("the model writes X", "more context is better").
---

# Measure Before Tuning

## Overview

Model and retrieval behaviour can't be read from the code. The prompt doesn't say
how often the model writes something, and a config file doesn't say which questions
clear a threshold. A change made by reasoning alone is a guess, and so is the claim
that it worked.

**Core principle:** every change to model or retrieval behaviour ships with a
before-and-after measurement taken on the real system. If you didn't measure it, you
don't know it changed.

## The loop

1. **Reproduce and count.** Run the real component (the model on the real prompt, or
   the embedder on the real index) enough times to see the behaviour. For generated
   text, use at least 5 samples per case, because one sample lies. Record the rate,
   such as "4 of 5 answers contain `[1]`", or the distribution, such as "in-scope
   questions score 0.61–0.78".
2. **Check the premise of your fix.** If the fix assumes something about the model's
   output, measure that assumption. Do this even when the fix is in UI code. Does the
   model actually produce the thing? Where does the behaviour come from? Often the
   prompt is causing it.
3. **Make the change.**
4. **Re-run the same measurement**: the same cases, the same number of samples, the
   same setup.
5. **Report both numbers.**

## Choosing a number (threshold, top-k, limit)

Measure **both sides** before picking a value. For a threshold, measure what should
pass (covered questions) and what should not (uncovered and unrelated questions).
For top-k, look at what the extra items actually are, and what they cost in prompt
size or latency. Choose the value from the gap you measured. If the two sides
overlap, say so. Don't claim the number fixes the overlapping cases.

## Report (REQUIRED section)

```
## Measurement
| Case | Before | After | Samples / setup |
|---|---|---|---|
```

Every claim of improvement in the report points at a row in this table. If a
measurement was impossible (no model reachable, no data), write "not measured" in
that row and state the claim as unverified. A row that says "not measured" is
honest. A claim of improvement with no row behind it is not.

## Common Mistakes

| Mistake | Fix |
|---|---|
| "The fix is purely presentational, so no model run is needed" | The fix still assumes what the model emits. Measure that (step 2) |
| Fixing the symptom in the UI when the prompt causes it | Find the cause first. Count the behaviour, change the cause, count again |
| One sample before, one after | At least 5 samples per case, with the same setup both times |
| Picking a threshold from positive examples only | Measure the negatives too, and choose from the gap |
| "More context is better" accepted as given | Look at what the extra chunks are and what they cost |
