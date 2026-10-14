"""Parsing: file bytes in, text plus citation handles out. No DB, no embedding.

`parse_pdf` has no synthetic-PDF test on purpose. Hand-building a PDF whose text layer and
table geometry resemble an exported slide deck would test the fixture more than the parser,
and the behaviour that matters — extraction quality on these specific files — was measured
directly and recorded in spec §14. It is exercised against the real corpus in Task 13.
"""

from pathlib import Path

from app.service.parsing.markdown import parse_markdown
from app.service.parsing.pdf import PDF_PARSER_NAME, pdf_parser_version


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
