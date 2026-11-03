# ADR-0012: Retrieval — dense vectors only, with a similarity threshold

- Status: Accepted
- Date: 2026-10-09

## Context

ADR-0007 fixed the embedding model (BGE-M3, 1024 dimensions) and gave it its own provider
abstraction. It did not say how retrieval itself works. The MVP design doc §7.4 settled two
points — exact search with no vector index, top-3 chunks into the prompt — and left the rest
open, which blocked Epic 5 from starting.

Two questions remained. First, whether to retrieve with dense vectors alone or to combine
them with a keyword retriever (hybrid retrieval, the standard production upgrade). Second,
what to do when the best match is still a poor match: the corpus is a single personal-finance
course, so a large fraction of plausible student questions fall outside it.

The corpus is mostly Traditional-Chinese PDF material that mixes English financial terms,
and totals a few thousand chunks. There is no evaluation set yet (it is the next epic), so
no retrieval change can currently be measured — only asserted.

## Decision

**Dense vectors only**, cosine distance over `document_chunks.embedding`, no vector index,
top-3.

**A similarity threshold gates injection.** Chunks scoring below
`RETRIEVAL_SIMILARITY_THRESHOLD` (default 0.5) are discarded. When nothing clears it, no
context is injected and no citation is emitted: the model answers from general knowledge and
the UI shows no sources. The prompt in that case is byte-identical to Epic 4's.

The threshold is an **uncalibrated estimate** and is recorded as such. BGE-M3 cosine
similarity typically lands at 0.5–0.8 for relevant pairs, while unrelated Chinese text still
scores 0.3–0.45 through shared language and domain. Calibration requires the evaluation set.

## Alternatives considered

- **Hybrid retrieval: dense + Postgres full-text search, fused with RRF.** The standard
  production answer, and it addresses a real weakness (below). It founders on Chinese word
  segmentation: Postgres' built-in parser emits a run of CJK characters as a single token, so
  the lexical half matches nothing but byte-identical strings. Making it work needs the
  `zhparser` or `pg_bigm` extension, and **Supabase offers neither**. The remaining route is
  to segment with jieba in Python and maintain a `tsvector` column — a second index to keep
  in sync at ingest time, plus a custom financial dictionary (without it, 內扣費用 segments
  into 內/扣/費用). Deferred, not rejected: it is a multi-day subsystem whose benefit cannot
  be demonstrated before the evaluation set exists.
- **Hybrid retrieval using BGE-M3's own sparse output.** Strictly better than the above, and
  worth recording because it is easy to miss: the M3 in BGE-M3 stands for Multi-Functionality,
  Multi-Linguality, Multi-Granularity, and the model natively emits dense vectors, **learned
  sparse lexical weights**, and ColBERT-style multi-vectors together — with no external
  segmenter. The obstacle is our serving path, not the model: the Ollama OpenAI-compatible
  `/embeddings` endpoint returns only the dense vector. Reaching the sparse half means using
  `FlagEmbedding` directly, which breaks the rule that embedding access goes through the
  provider abstraction. Deferred as the cheaper of the two hybrid routes.
- **Dense top-10 followed by LLM reranking.** Usually improves precision. Rejected on latency:
  it adds a full model round-trip, and first-token latency is already 32–52s on the
  development machine — measured as the project's worst defect. Spending more of it to improve
  ranking is the wrong trade for this product.
- **An HNSW or IVFFlat index on the embedding column.** Rejected per design §7.4: a few
  thousand chunks scan in milliseconds, and both are *approximate* indexes, so they trade
  recall for speed we do not need. An index becomes correct once the corpus grows by orders
  of magnitude.
- **No threshold — always inject the top-3.** Simplest, and the common tutorial default.
  Rejected: asked "什麼是期貨" against a corpus covering only ETFs, it injects ETF passages
  *and cites them as sources*. A wrong citation is worse than no citation, because citation
  credibility is this product's core asset — the whole reason for Epic 5 is that the model's
  unsourced answers could not be checked.
- **Telling the user the material does not cover the topic.** Honest, and a good fit for the
  product's framing as a course assistant. Rejected for the MVP as a worse beginner experience,
  and because it is really this ADR's decision plus different UI handling — it can be layered
  on later without changing retrieval. **Amended 2026-11-03: layered on, as predicted, without
  changing retrieval.** What was rejected was *refusing to answer*; the answer still comes. What
  was missing was any signal distinguishing it from a grounded one. Measured on the real corpus,
  the ungrounded answer to "什麼是永續期貨合約?" invented a 20% drop, garbled its own analogy,
  and omitted leverage and liquidation entirely, while rendering identically to a grounded
  answer — the absence of a citation list is a signal only to a reader who knows the list
  exists. The notice is computed from the retrieval result, not asked of the model: on this
  same branch, a model told not to cite numbers or page numbers obeyed the letter and invented
  a source name instead.

## Consequences

- **Dense retrieval loses exact literal matches, and this will show up in this product.**
  Embedding compresses meaning, so 0050, 0056 and 006208 sit very close together — they are
  all "Taiwanese ETF tickers". A question about 0056 can retrieve the passage about 0050. The
  ability to compress meaning *is* the reason precise surface forms are lost; it is one
  mechanism, not a bug to be fixed in place. Mitigation is the BGE-M3 sparse route above.
- Retrieval is a sequential scan. This is correct at current scale and becomes wrong silently
  as the corpus grows — so corpus size is a thing to watch, not a thing to assume.
- The threshold is a single tunable number with a documented, unvalidated default. The
  evaluation set must calibrate it; `messages.retrieval_sources` therefore stores each chunk's
  `similarity`, so the calibration has historical data to work from.
- The no-match path is the only path that can regress Epic 4's behaviour, and it cannot: with
  no chunks the prompt is unchanged. This is asserted by a test comparing `build_messages`
  output with and without chunks.
- Embedding failure at query time degrades to no-RAG rather than failing the turn, which is
  what makes ADR-0007's fault-isolation argument observable instead of merely stated.
- **An empty result has three causes and only one is a fact about the material**, so
  `RetrievalService.search()` reports `grounded` / `no_match` / `unavailable` rather than just
  a list. Telling a student "the course does not cover this" during an embedding outage would
  be a falsehood repeated on every answer until the outage ended, and the chunk list alone
  cannot tell the two apart. `messages.retrieval_sources` carries the same three states —
  citations, `[]` for a search that matched nothing, `NULL` for one that never ran — so a
  reloaded conversation shows what the stream showed. This reverses the earlier choice to
  collapse "no citations" to `NULL` for a single representation; one representation was
  cheaper only while the distinction did not matter.
