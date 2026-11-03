"""Parsing: file bytes in, text plus citation handles out. No DB, no embedding.

The PDF fixture is a hand-built 874-byte file with one ruled 2x2 table and one prose line,
written without reportlab so the suite gains no dependency. It exists because the table/prose
separation is where a citation's correctness is decided, and nothing else can pin it.
"""

from pathlib import Path

from app.service.parsing.markdown import parse_markdown
from app.service.parsing.pdf import (
    PDF_PARSER_NAME,
    _clamp_bbox,
    parse_pdf,
    pdf_parser_version,
)


def test_pdf_parser_is_identified_for_the_document_record():
    # Recorded on the document so a parser change can be found and reindexed.
    assert PDF_PARSER_NAME == "pdfplumber"
    assert pdf_parser_version()


def test_markdown_splits_on_headings(tmp_path: Path):
    path = tmp_path / "notes.md"
    path.write_text(
        "# 複利\n複利是利息再滾利息。\n\n## 分散風險\n不把雞蛋放在同一個籃子。\n",
        encoding="utf-8",
    )
    sections = parse_markdown(path)
    assert [s.section_title for s in sections] == ["複利", "分散風險"]
    assert sections[0].text == "複利是利息再滾利息。"
    assert sections[1].text == "不把雞蛋放在同一個籃子。"


def test_markdown_text_before_the_first_heading_uses_the_filename(tmp_path: Path):
    path = tmp_path / "preamble.md"
    path.write_text("沒有標題的開場說明。\n\n# 複利\n內容。\n", encoding="utf-8")
    sections = parse_markdown(path)
    assert sections[0].section_title == "preamble"
    assert sections[0].text == "沒有標題的開場說明。"


def test_markdown_drops_empty_sections(tmp_path: Path):
    path = tmp_path / "notes.md"
    path.write_text("# 空的\n\n# 有內容\n內容。\n", encoding="utf-8")
    assert [s.section_title for s in parse_markdown(path)] == ["有內容"]


def test_markdown_with_no_headings_is_one_section(tmp_path: Path):
    path = tmp_path / "flat.md"
    path.write_text("就只是一段文字。\n", encoding="utf-8")
    sections = parse_markdown(path)
    assert len(sections) == 1
    assert sections[0].section_title == "flat"


def test_markdown_empty_file_gives_no_sections(tmp_path: Path):
    path = tmp_path / "empty.md"
    path.write_text("", encoding="utf-8")
    assert parse_markdown(path) == []


FIXTURE = Path(__file__).parent / "fixtures" / "table_and_prose.pdf"


def test_pdf_extracts_a_ruled_table_as_a_grid():
    [page] = parse_pdf(FIXTURE)
    assert page.page_number == 1
    assert page.tables == [[["HEADA", "HEADB"], ["CELLA", "CELLB"]]]


def test_pdf_prose_excludes_the_table_area():
    # The table is persisted separately as a Markdown chunk. Leaving its cells in the prose
    # text too would store the same content twice, the second copy in extract_text()'s
    # reading order — which is the mis-adjacency ADR-0013 exists to remove.
    [page] = parse_pdf(FIXTURE)
    assert "PROSE ONLY LINE" in page.text
    assert "CELLA" not in page.text
    assert "HEADA" not in page.text


def test_clamp_bbox_keeps_a_table_inside_the_page():
    # pdfplumber's find_tables can report a bbox a fraction outside the MediaBox, and
    # outside_bbox then raises ValueError. Measured on the real corpus: a table at
    # y1=540.66 on a 540-high page aborted the whole ingest.
    assert _clamp_bbox((60.96, 28.75, 894.04, 540.66), (0, 0, 960, 540)) == (
        60.96,
        28.75,
        894.04,
        540,
    )


def test_clamp_bbox_leaves_an_inside_table_alone():
    box = (10.0, 20.0, 100.0, 200.0)
    assert _clamp_bbox(box, (0, 0, 612, 792)) == box


def test_clamp_bbox_rejects_a_box_with_no_overlap():
    # Fully outside the page: nothing to exclude, and a zero/inverted box would make
    # outside_bbox raise too.
    assert _clamp_bbox((700, 800, 900, 900), (0, 0, 612, 792)) is None
