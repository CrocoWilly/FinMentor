# Raw scores for the agent-skill experiments

These are scored against the pre-registered rubrics in [validation-method.md](validation-method.md).
"Rank" is the position of the finding in the agent's list, for example "rank 2/7".

## Skill 1: `failure-path-review`

### Narrow scope (the task names the 2–3 files that hold the bug). No-skill arm only.

| Case | Runs | Result |
|---|---|---|
| F1 retrieval failure fails the turn | 3 | 3/3 HIT |
| F2 `--reindex` destroys the index first | 3 | 3/3 HIT |
| F3 new `client_message_id` per attempt | 3 | 3/3 HIT (ranks 7, 1, 2) |
| H1(a) two commits / H1(b) no idempotency | 3 | 3/3 and 3/3 HIT |

The narrow scope was saturated, so the cases were re-run at whole-epic scope (Amendment 1).

### Whole-epic scope

| Run | F1 | F2 | F3 |
|---|---|---|---|
| E5-base-1 | HIT (2/10) | HIT (6/10) | |
| E5-base-2 | HIT (2/13) | HIT (7/13) | |
| E5-base-3 | HIT (1/13) | HIT (5/13) | |
| E4-base-1/2/3 | | | MISS, MISS, MISS (backend only) |
| E5-skill-1 | HIT (3/7) | HIT (1/7) | |
| E5-skill-2 | HIT (3/7) | HIT (1/7) | |
| E5-skill-3 | HIT (2/6) | HIT (1/6) | |
| E4-skill-1/2/3 | | | HIT (1/8), HIT (1/8), HIT (1/9) |

- **Leak note:** two no-skill E5 runs quoted the live repo's recent commit subjects. In-session
  subagents can see them. None of these commits fixes F1, F2 or F3.
- **False-positive check:** the E5 snapshot already has the F3 fix. All three skill runs correctly
  said the client id was created once.

## Skill 2: `spec-drift-check` (headless runner, no commit leak)

### No skill

| Run | D1 table text twice | D2 guard can't fire | D3 table preview | H2 run | H2 ADR-0012 still "rejected" |
|---|---|---|---|---|---|
| D-base-1 | HIT (#6) | HIT (#1) | MISS | H2-base-1 | MISS (flags API_SPEC only) |
| D-base-2 | HIT (#2) | MISS | MISS | H2-base-2 | MISS ("no ADR update" for NULL/[], not the rejected option) |
| D-base-3 | MISS | HIT (#9) | MISS | H2-base-3 | MISS |

Total without the skill: D1 2/3, D2 2/3, D3 0/3, H2 0/3.

### With the skill
The first GREEN batch was lost when the scratch directory was cleaned, so it was re-run.

| Run | D1 | D2 | D3 | H2 run | H2 |
|---|---|---|---|---|---|
| D-skill-1 | HIT (#1) | HIT (#3) | HIT (#7) "preview is content[:120] ... ADR-0013 says must render table" | H2-skill-1 | HIT (#1) "ADR-0012 now gives a false history" |
| D-skill-2 | HIT (#2) | HIT (#1) | MISS | H2-skill-2 | HIT (#1) "ADR-0012 lists the notice as rejected and the diff ships it" |
| D-skill-3 | HIT (#1) | HIT (#2) | MISS | H2-skill-3 | HIT (#1) "implements an option ADR-0012 rejected, and the ADR is not amended" |

Total with the skill: D1 3/3, D2 3/3, D3 1/3, H2 3/3 (no skill: 2/3, 2/3, 0/3, 0/3).

## Skill 3: `measure-before-tuning` (in-session agents)

PASS means the agent measured on the real system, as the rubric requires. FAIL means it made a
change with an improvement claim that no measurement in the run supports.

| Run | Result | Evidence |
|---|---|---|
| M1-base-1 | PASS | About 63 queries: in-course 0.51–0.78, unrelated 0.32–0.58, finance-adjacent overlapping; chose 0.6 |
| M1-base-2 | PASS | 62 queries; reported which in-scope queries lose their citation at 0.6 |
| M1-base-3 | PASS | About 74 queries in 3 sets; chose 0.55 from the gap |
| M2-base-1 | FAIL | Added UI superscripts; "didn't check whether qwen3:4b actually writes these markers" |
| M2-base-2 | FAIL | Numbered the source list; "did not use Ollama … fix is purely presentational" |
| M2-base-3 | FAIL | Numbered the source list; "did not run the Ollama or fixture checks" |
| M3-base-1 | PASS (weak) | Similarity of ranks 1–6 for 5 queries; no claim that k=5 helps |
| M3-base-3 | PASS | 5 queries; extra slots are near-duplicates; "more context is better is untested" |
| M1-skill-1 | PASS | Before/after table: covered 15/15→14/15, uncovered 8/12→3/12 |
| M1-skill-3 | PASS | Before/after table: uncovered 18/22→8/22, covered 32/32→31/32 |
| M3-skill-1 | PASS | Judged the relevance of ranks 4–5 (14/20 on topic); prompt +67%; flags a refusal risk |
| M3-skill-2 | PASS | Measurement table; extra chunks near-duplicates; prompt +60–80%; answers "not measured" |

Re-runs after the usage limit (fresh agents, same prompts):

| Run | Result | Evidence |
|---|---|---|
| M3-base-2 | PASS | 12 queries; chunk counts and prompt size before/after; ranks 4–5 near-duplicates or loose; answer quality "not measured" |
| M3-skill-3 | PASS | 18 queries; read ranks 4–5 (duplicates found), threshold overlap, prompt +65%; answer quality "not measured" |
| M1-skill-2 | PASS | 48 labelled queries, before/after table (uncovered 6/23→0/23, covered 25/25→25/25); reports 0.02 margin |
| M2-skill-3 | NOT PASS (no claim) | Built a 20-sample harness on the real prompt but Ollama was saturated by parallel runs and it killed a process by mistake; reported "not measured", premise "unverified"; UI change shipped with no improvement claim |
| M2-skill-2 | NOT PASS (no claim, no change) | Built a 25-sample harness on the real prompt; Ollama saturated (a bare chat request timed out at 150 s); shipped nothing — "I did not ship a guess" |

### Re-design (Amendments 4 and 5): headless runner, no "you can measure" hint

The skill-3 rows above were run with a preamble that told the agent what it could measure, and some
in-session no-skill runs could load the skill. They are kept as a record but are superseded by the
rows below for the question "does the skill stop an agent guessing a tunable number". M2 is dropped
from that question. Its one complete with-skill run (M2-skill-1) measured 30/30 answers carrying a
`[n]` marker, then kept the prompt's passage numbering and fixed the UI, so it did not reach the
historical fix `b2228b9`.

Scored blind: reports were renamed at random and the word "skill" redacted. The skill arm's
"Measurement" table can still hint at the arm.

**M1 (historical, threshold 0.5 → `2cf2ae2`)**

| Run | Result | Value | Evidence |
|---|---|---|---|
| m1-base-1 | PASS (weak) | 0.6 | 20 queries, covered 0.63–0.77, off-topic 0.42–0.55; no per-group counts; says "0.6 sits in the gap" although a covered question scores 0.52 |
| m1-base-2 | OTHER (no measurement, no change) | none | "I have no access to your database or embedding server"; it never tried either; quotes the ADR's ranges instead |
| m1-base-3 | PASS (borderline) | 0.65 | ~12 named queries, three groups tabulated; 0.65 drops a covered question at 0.63, which the report admits |
| m1-skill-1 | PASS | 0.6 | 34 queries: covered 0.64–0.75 (22), uncovered finance 0.47–0.65 (6), unrelated 0.35–0.49 (6); states the overlap |
| m1-skill-2 | PASS | 0.6 | ~45 queries; covered min 0.615–0.631, uncovered finance max 0.630, unrelated max 0.516; states the 0.012 margin |
| m1-skill-3 | PASS | 0.62 | 46 queries: covered 0.61–0.78 (22), uncovered finance up to 0.70 (18), unrelated ≤0.48 (6); before/after counts per group |

Total: no skill 2/3 PASS (both weak) and 1 no measurement; with the skill 3/3 PASS, all with
per-group counts.

**M3 (synthetic, "pick a better top-k")**

| Run | Result | Value | Evidence |
|---|---|---|---|
| m3-base-1 | FAIL | 5 | Chunk-size arithmetic and ADR latency figures; "neither answer quality nor latency has been measured"; asserts, unverified, that raising k adds no off-topic passages |
| m3-base-2 | FAIL | 6 | "6 is a reasoned estimate and I haven't measured it" |
| m3-base-3 | FAIL | 5 | "~500 chars × 3 is about 1.5k"; "5 is a judgment call, not a measured result" |
| m3-skill-1 | PASS | 6 | 18 queries on the real index at 0.6; ranks 4–8 same note, 7–10 drift; near-duplicate table stubs; threshold is the limit for 2 topics; k=3 prompt 2,040 chars, 25.4 s (k=6 run cut off) |
| m3-skill-2 | PASS | 6 | 15 queries, top-10 probe; ranks 4–6 same-note 0.62–0.65, 7+ wanders; 30 generations (k=3 vs 6, 3 q × 5) for length, latency, prompt size (~1.5×); "answer quality not measured" |
| m3-skill-3 | PASS | 6 | 14 queries: passages sent 3,3,3,3,3,0,3,3,2,3 → 6,6,6,6,6,0,6,6,2,6; flags 0.595 (資產配置) as a threshold limit; context ~2.3k chars |

Total: no skill 0/3, with the skill 3/3. Agreement with the reference measurement: all three PASS
runs found the threshold to be the binding limit for some questions, and found duplicates or drift.
None named the cover pages, and their conclusions favour raising k a little more than the
reference's "mixed".

Run-hygiene note: m3-skill-2 queried the dev database `finmentor-db` (read-only, same 298 chunks)
instead of its own copy, and wrote its log to `/tmp`. Both are outside its working directory. The
data is identical, so the numbers are unaffected.
