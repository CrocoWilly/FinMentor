# ADR-0013: Chunking — merge adjacent pages, and extract tables structurally

- Status: Accepted
- Date: 2026-10-10

## Context

The MVP design doc made two chunking decisions before anyone had looked at the corpus:

- §7.2: chunks **never cross a page**, because the page number is the only citation basis
  and a chunk spanning pages would be mislabelled.
- §5.1: `chunk_type` keeps its enum but the MVP emits only `text`; `table` and
  `figure_caption` are not implemented.

Both are reasonable for prose documents. The corpus turned out to be **lecture slides**:
11 PDFs, 775 pages, exported from presentation software. A throwaway pdfplumber probe over
the real files measured:

- 124,839 characters extracted; Chinese intact; not scanned images. **pdfplumber is
  adequate, so the PyMuPDF/AGPL trade-off §7.2 held in reserve never has to happen.**
- Non-empty pages: 697. Characters per page: **median 146**, mean 178, p90 334, max 823.
- Pages containing a table: **230/697 (33%)**, holding **35% of all extracted text**.
  Worst files: 82%, 75%, 71%, 43%.

Two consequences follow, and neither was visible from the documents alone.

A 146-character page is too small to be a retrieval unit. The embedding of a slide
fragment ("資產配置的三大原則" plus three bullets) carries thin semantics, and the chunk is
too short to give the generator usable context. The original 400-character chunk size with
80 characters of overlap would also essentially never fire, since p90 is 334.

More seriously, `extract_text()` flattens a table in visual-row order, which **interleaves
columns and asserts adjacencies that are not in the source**. On one measured page a
dimension label appears after its own description, and one term is split across two lines
that belong to different columns. This is not graceful degradation — it manufactures text
that a language model will read as fact, in a product whose entire purpose is to stop the
model stating things that are not true.

## Decision

**Merge adjacent pages** up to `CHUNK_TARGET_CHARS` (500), recording `page_start` and
`page_end` on the chunk. Citations render a range ("第 10–12 頁") when the chunk spans
pages. There is no overlap parameter: splitting almost never happens at this page size, so
an overlap setting would never take effect, and a parameter that cannot fire is worse than
no parameter.

**Extract tables structurally.** For each page, `find_tables()` locates tables,
`extract_tables()` reads their cells, and each table is serialised as Markdown into its own
chunk with `chunk_type='table'`. Recovery was **verified** on the two worst measured pages:
both come back correctly aligned, the dimension label sits beside its own description again,
and a ticker's management fee is attached to the right ticker. The remaining area of the page yields plain text. A table
is never merged with surrounding prose: its meaning is self-contained and neighbouring
bullets only dilute it.

**Discard chunks shorter than `CHUNK_MIN_CHARS` (40).**

This **reverses design §5.1** (tables are now implemented) and **relaxes the letter of
design §7.2** (chunks may cross pages).

Relaxing §7.2 preserves its stated reason. The rule existed because a chunk spanning pages
would be mislabelled — and "第 10–12 頁" is not a mislabelling, it is an accurate one. What
§7.2 actually forbids is a citation that points somewhere the text is not; a page range
does not do that. `document_pages` is unaffected and still stores each page's `raw_text`,
so re-chunking never requires re-parsing the PDFs.

## Alternatives considered

- **Keep one chunk per page.** Honours §7.2 literally and keeps citations single-page.
  Rejected: 697 fragments averaging 178 characters is a worse retrieval index, and the
  damage is the kind that cannot be measured before the evaluation set exists — so it would
  be an invisible quality loss rather than a visible one.
- **Retrieve by page, then inject neighbouring pages as context** (the small-to-big
  pattern). Keeps citations precise to one page and gives the generator more context.
  Rejected as the primary fix because the embedding is still computed over a
  146-character fragment: it improves the generation context but not retrieval itself,
  which is the actual problem. Worth revisiting on top of merging if context proves thin.
- **Skip pages containing tables entirely.** Honours §5.1 at the lowest cost and refuses to
  index corrupted text. Rejected: it would drop 35% of the corpus, and three of the eleven
  files are over 70% table pages — they would be close to absent from the knowledge base.
- **Ingest the flattened table text as-is** (the original §5.1 plan). Rejected once
  measured: the assumption behind §5.1 was that losing table structure degrades gracefully.
  It does not; it produces confident wrong adjacencies about fees and tickers, which is the
  precise failure Epic 5 exists to eliminate.
- **Render table pages to images and run OCR or a vision model.** Highest fidelity for
  complex layouts. Rejected as a multi-day subsystem with a GPU dependency, when
  `extract_tables()` already returns the cells.

## Consequences

- `document_chunks` **loses `page_id` and `chunk_index`**. A chunk spanning three pages
  cannot have one meaningful page FK, and a per-page index is meaningless once chunks merge.
  `page_start` / `page_end` fully describe the span; deletion is still covered by the
  CASCADE from `documents`.
- `chunk_type='table'` becomes real, so retrieval can return a table and the UI must render
  Markdown table content inside a citation preview.
- Citation strings are now two shapes (single page, page range). The frontend branches on
  `page_start == page_end`.
- Floating text boxes in slide layouts still scramble reading order — one measured page
  interleaves a vertical text box with a bullet list into something unreadable. There is no
  cheap fix, but such fragments are short, so `CHUNK_MIN_CHARS` removes most of them. Some
  low-quality chunks will survive; the evaluation set is where that gets quantified.
- `find_tables()` over-detects: aligned slide layouts can look like tables, so 33% is an
  upper bound on the affected corpus. **Amended 2026-10-10 after verifying `extract_tables()`
  on the real files:** over-detection is *not* harmless. A prose slide was detected as a
  4x5 table with the whole paragraph in one cell and three empty rows — no information is
  lost, but serialising that as Markdown yields an absurd single-cell table. Ingestion
  therefore guards against degenerate detections (one or fewer non-empty cells) and routes
  them down the plain-text path. The same check also covers the `33%` figure being an upper
  bound: a misdetected page simply becomes text.
- Cell text retains the source's line-wrap whitespace ("流 動性佳"), so cells are normalised
  with `" ".join(cell.split())` before serialisation.
- The corpus is ~230 text chunks plus table chunks, which reinforces ADR-0012's decision not
  to build a vector index.
- **Two design-doc decisions were reversed by measuring the corpus rather than by argument.**
  The probe cost ten minutes and the measurements are recorded in the Epic 5 spec §14, so
  the reversal is auditable rather than asserted.
