# ADR-0008: Traditional-Chinese output via OpenCC post-processing

- Status: Accepted
- Date: 2026-07-23

## Context

The audience is a Traditional-Chinese personal-finance course; all user-facing model
output must be Traditional Chinese with Taiwanese phrasing. The leading open-weight model
for Chinese financial reasoning at 8B (Qwen family) intermittently drifts into Simplified
Chinese, and a system-prompt instruction to "reply in Traditional Chinese" does not fully
suppress this — drift reappears mid-response, unpredictably.

## Decision

Guarantee Traditional-Chinese output by post-processing every model response through
**OpenCC** with the `s2twp` profile (Simplified → Traditional, including Taiwanese idioms)
before it is shown to the user or persisted. The system prompt still requests Traditional
Chinese as a first line of defence; OpenCC is the guarantee.

## Alternatives considered

- **System prompt only** — zero added dependency, but empirically unreliable; the whole
  point is that the prompt does not hold. Rejected as insufficient.
- **Pick a natively-Traditional model (Llama-3-Taiwan-8B / Breeze)** to avoid conversion
  — removes drift, but these trail Qwen on general reasoning and long-form organisation.
  Rather than sacrifice answer quality for script correctness, we keep the stronger model
  and fix the script mechanically. (The final model is still decided by the week-2 eval
  bake-off, ADR-0005; OpenCC applies regardless of which wins.)
- **Fine-tune / constrained decoding for script** — disproportionate effort for a problem
  a deterministic converter solves in one pass.

## Consequences

- Output script is deterministic and independent of model choice, so the model can be
  swapped without reopening the language question.
- A post-processing hook sits in the streaming path; it must convert incrementally so it
  does not add latency or break token streaming (convert per-flush, not only at the end).
- OpenCC conversion is lossless for this direction and safe on already-Traditional text,
  so applying it unconditionally is correct.
- Because Phase-1 development already uses Qwen, the drift is visible from week 1 rather
  than surfacing right before the demo.
