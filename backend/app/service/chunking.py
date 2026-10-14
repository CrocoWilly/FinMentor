"""Turning extracted text into retrievable chunks. Pure — no DB, no I/O.

The corpus is lecture slides with a median of 146 characters per page, so the operation
is *merging* adjacent units up to a target size, not splitting them (ADR-0013). A chunk
therefore carries a page range, and a citation renders that range.
"""

from dataclasses import dataclass

# A table detection with fewer than this many non-empty cells is treated as a false
# positive: find_tables() reads aligned slide layouts as tables.
_MIN_NON_EMPTY_CELLS = 2


@dataclass(frozen=True)
class SourceUnit:
    """One atomic piece of extracted text plus the handle a citation would use.

    PDF units carry a page_number; Markdown units carry a section_title.
    """

    text: str
    page_number: int | None = None
    section_title: str | None = None


@dataclass(frozen=True)
class Chunk:
    content: str
    chunk_type: str
    page_start: int | None
    page_end: int | None
    section_title: str | None


def _build(units: list[SourceUnit]) -> Chunk:
    pages = [u.page_number for u in units if u.page_number is not None]
    return Chunk(
        content="\n".join(u.text for u in units),
        chunk_type="text",
        page_start=min(pages) if pages else None,
        page_end=max(pages) if pages else None,
        section_title=units[0].section_title,
    )


def merge_units_into_chunks(
    units: list[SourceUnit],
    *,
    target_chars: int,
    min_chars: int,
) -> list[Chunk]:
    """Merge consecutive units up to `target_chars`.

    A unit already over the target becomes its own chunk, uncut: splitting mid-page would
    keep the page range accurate but mangle the sentence, and the measured maximum page is
    823 characters, well inside the embedding model's context.

    A trailing group under `min_chars` is folded into the previous chunk rather than
    discarded, because the last pages of a deck are short but real. It is only dropped
    when there is no previous chunk to fold into.
    """
    groups: list[list[SourceUnit]] = []
    current: list[SourceUnit] = []
    length = 0

    for unit in units:
        text = unit.text.strip()
        if not text:
            continue
        unit = SourceUnit(text=text, page_number=unit.page_number, section_title=unit.section_title)
        if current and current[0].section_title != unit.section_title:
            groups.append(current)
            current, length = [], 0
        current.append(unit)
        length += len(text)
        # Accumulate *to* the target, not below it: flush once the target is reached, so a
        # chunk may overshoot slightly. Capping it instead (testing the prospective length
        # before appending) fragments the corpus — at the measured 178 chars/page it would
        # stop at two pages, giving ~349 chunks instead of the ~230 the spec predicts.
        if length >= target_chars:
            groups.append(current)
            current, length = [], 0

    if current:
        groups.append(current)

    chunks = [_build(g) for g in groups]

    # Fold a too-short tail backwards; drop it only if it stands alone.
    if len(chunks) > 1 and len(chunks[-1].content) < min_chars:
        tail = chunks.pop()
        previous = chunks[-1]
        if previous.section_title == tail.section_title:
            pages = [
                p
                for p in (previous.page_start, previous.page_end, tail.page_start, tail.page_end)
                if p is not None
            ]
            chunks[-1] = Chunk(
                content=f"{previous.content}\n{tail.content}",
                chunk_type="text",
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                section_title=previous.section_title,
            )
        # A tail in a different section is dropped rather than merged across the boundary.

    return [c for c in chunks if len(c.content) >= min_chars]


def _cell(value: str | None) -> str:
    """Collapse the line-wrap whitespace extract_tables() preserves ('流\\n動性佳')."""
    return " ".join((value or "").split())


def serialise_table(rows: list[list[str | None]]) -> str | None:
    """Render a detected table as Markdown, or None if the detection is degenerate.

    Degenerate means at most one non-empty cell — the signature of find_tables() reading a
    prose slide as a table. Serialising that would produce an absurd single-cell table, so
    the caller falls back to treating the text as prose.
    """
    grid = [[_cell(c) for c in row] for row in rows]
    if sum(1 for row in grid for cell in row if cell) < _MIN_NON_EMPTY_CELLS:
        return None

    width = max(len(row) for row in grid)
    padded = [row + [""] * (width - len(row)) for row in grid]
    header, *body = padded
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def flatten_cells(rows: list[list[str | None]]) -> str:
    """Recover a degenerate detection's text as prose, so nothing is lost."""
    return " ".join(cell for row in rows for cell in (_cell(c) for c in row) if cell)
