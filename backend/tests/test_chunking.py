"""Chunking is pure, so it is cheap to test exhaustively — and it decides whether a
citation points at the right pages, which is the product's core claim."""

from app.service.chunking import (
    SourceUnit,
    is_degenerate,
    merge_units_into_chunks,
    serialise_table,
)


def _units(*pairs: tuple[int, str]) -> list[SourceUnit]:
    return [SourceUnit(text=text, page_number=page) for page, text in pairs]


def test_short_adjacent_pages_merge_into_one_chunk():
    # The real corpus is slides: a median of 146 chars per page.
    chunks = merge_units_into_chunks(
        _units((1, "甲" * 100), (2, "乙" * 100), (3, "丙" * 100)),
        target_chars=500,
        min_chars=40,
    )
    assert len(chunks) == 1
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 3


def test_merging_stops_at_the_target_length():
    chunks = merge_units_into_chunks(
        _units((1, "甲" * 300), (2, "乙" * 300), (3, "丙" * 300)),
        target_chars=500,
        min_chars=40,
    )
    assert len(chunks) == 2
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)
    assert (chunks[1].page_start, chunks[1].page_end) == (3, 3)


def test_a_single_page_over_target_becomes_its_own_chunk_uncut():
    # Splitting mid-page would make the page range right but the text mangled; the
    # measured maximum is 823 chars, which the embedding model handles comfortably.
    chunks = merge_units_into_chunks(_units((7, "甲" * 900)), target_chars=500, min_chars=40)
    assert len(chunks) == 1
    assert len(chunks[0].content) == 900
    assert (chunks[0].page_start, chunks[0].page_end) == (7, 7)


def test_trailing_short_remainder_merges_backwards_rather_than_vanishing():
    # Review Focus 3: the last pages of a deck are often a thank-you slide. Dropping a
    # short remainder would silently lose real content from the end of every document.
    chunks = merge_units_into_chunks(
        _units((1, "甲" * 480), (2, "乙" * 10)),
        target_chars=500,
        min_chars=40,
    )
    assert len(chunks) == 1
    assert chunks[0].content.endswith("乙" * 10)
    assert chunks[0].page_end == 2


def test_a_lone_short_unit_is_dropped_when_there_is_nothing_to_merge_into():
    # Floating text boxes produce unreadable fragments, and they are short.
    assert merge_units_into_chunks(_units((1, "本益比")), target_chars=500, min_chars=40) == []


def test_empty_and_whitespace_units_are_ignored():
    chunks = merge_units_into_chunks(
        _units((1, ""), (2, "   \n  "), (3, "丙" * 100)),
        target_chars=500,
        min_chars=40,
    )
    assert len(chunks) == 1
    assert (chunks[0].page_start, chunks[0].page_end) == (3, 3)


def test_no_units_gives_no_chunks():
    assert merge_units_into_chunks([], target_chars=500, min_chars=40) == []


def test_sections_never_merge_across_a_section_boundary():
    # Markdown sources cite a section title, so merging two sections would make the
    # citation wrong in exactly the way page-crossing was forbidden to prevent.
    units = [
        SourceUnit(text="甲" * 50, section_title="複利"),
        SourceUnit(text="乙" * 50, section_title="分散風險"),
    ]
    chunks = merge_units_into_chunks(units, target_chars=500, min_chars=40)
    assert [c.section_title for c in chunks] == ["複利", "分散風險"]
    assert all(c.page_start is None and c.page_end is None for c in chunks)


def test_merged_text_chunks_are_typed_text():
    chunks = merge_units_into_chunks(_units((1, "甲" * 100)), target_chars=500, min_chars=40)
    assert chunks[0].chunk_type == "text"


def test_serialise_table_produces_a_markdown_table():
    rows = [
        ["分類維度", "說明", "常見子類別舉例"],
        ["債券發行主體", "依據發行者是政府或公司", "公債 ETF、公司債 ETF"],
    ]
    out = serialise_table(rows)
    assert out is not None
    lines = out.splitlines()
    assert lines[0] == "| 分類維度 | 說明 | 常見子類別舉例 |"
    assert lines[1] == "| --- | --- | --- |"
    assert lines[2] == "| 債券發行主體 | 依據發行者是政府或公司 | 公債 ETF、公司債 ETF |"


def test_serialise_table_normalises_line_wrap_whitespace_inside_cells():
    # extract_tables() keeps the source's line breaks: "流\n動性佳" -> "流 動性佳".
    out = serialise_table(
        [["ETF 代碼", "特點"], ["00679B", "規模大，流\n動性佳，管理費屬中低水\n準"]]
    )
    assert out is not None
    assert "流 動性佳，管理費屬中低水 準" in out
    assert "\n" not in out.splitlines()[2]


def test_serialise_table_treats_none_cells_as_empty():
    out = serialise_table([["a", None], [None, "b"]])
    assert out is not None
    assert out.splitlines()[0] == "| a |  |"


def test_degenerate_detection_returns_none():
    # find_tables() misreads prose slides: one filled cell, the rest empty. Measured on
    # note11 page 10, which came back as a 4x5 "table" holding one paragraph.
    rows = [[None] * 5, [None] * 5, [None] * 5, ["整段文字" * 20, None, None, None, None]]
    assert serialise_table(rows) is None


def test_single_cell_table_is_degenerate():
    assert serialise_table([["只有一格"]]) is None


def test_empty_table_is_degenerate():
    assert serialise_table([]) is None
    assert serialise_table([[None, None]]) is None


def test_is_degenerate_is_the_shared_predicate():
    # The PDF parser uses this to decide what NOT to exclude from the prose text, so the
    # rule must live in one place rather than being duplicated there.
    assert is_degenerate([[None] * 5, ["整段文字", None, None, None, None]]) is True
    assert is_degenerate([["a", "b"], ["c", "d"]]) is False
