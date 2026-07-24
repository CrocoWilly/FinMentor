# ADR-0005: Inference path — local → rented GPU → US-hosted fallback

- Status: Accepted
- Date: 2026-07-23
- Supersedes: the original PRD ADR-005 (Ollama Phase 1 → vLLM Phase 2)

## Context

The project has three simultaneous pressures on inference: keep student conversation data
private and off untrusted infrastructure; keep cost near zero; and give the maintainer
genuine hands-on local-inference experience (a stated portfolio goal). The dev machine is
an M4 MacBook Air with 16 GB unified memory, which can run an 8B model but has weak prompt
prefill — poor for judging UX or running a demo. The product must ultimately deploy to the
cloud, and a live demo must not die if one GPU host goes down.

## Decision

A single open-weight model runs across three stages behind one provider interface:

1. **Development** — local Ollama on the M4 (free, private, builds local-inference skill).
2. **Deploy / demo** — rented GPU running vLLM, billed per second, shut down when idle.
3. **Fallback** — a US-hosted OpenAI-compatible endpoint serving the same model.

Provider selection is an environment-variable (`base_url`) change, not a code change,
because Ollama, vLLM, and hosted endpoints all speak the OpenAI-compatible API.

## Alternatives considered

- **Original plan: Ollama → vLLM only** — no hosted fallback, so a dead GPU host on demo
  day kills the demo, and early development is gated on GPU availability. Rejected.
- **Hosted API only (e.g. GPT/Gemini)** — simplest and cheapest at this scale, but
  abandons the local-inference learning goal entirely and sends student data to a
  third party. Rejected on both counts.
- **Local only** — maximal privacy and zero cost, but the M4's slow prefill makes it
  unfit for demo/UX, and the PRD requires cloud deployability. Rejected as the sole path.
- **China-hosted Qwen API (DashScope)** — cheapest hosted Qwen, but routes student data
  to infrastructure the maintainer does not trust. Rejected outright.

## Consequences

- Because all three stages run the *same* open-weight model, prompts, the eval set, and
  the embedding index survive every transition — no rework when moving stages.
- `OllamaProvider` need not exist; only `OpenAICompatibleProvider` and `MockProvider` do.
- Rented GPU must use per-second billing with weights on a network volume, or cold-start
  download time gets billed repeatedly. AWQ 4-bit quantisation lets an 8B model + BGE-M3
  share a 16 GB GPU, and doubles as the P2 quantisation experiment.
- The specific model (Qwen3-8B vs Llama-3-Taiwan-8B) is deliberately deferred to a week-2
  eval-set bake-off; this ADR fixes the *path*, not the model.
