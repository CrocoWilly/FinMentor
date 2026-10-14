"""Markdown parsing: ATX headings become section titles, which are how a Markdown
source is cited (design doc 7.3 — PDFs cite a page, Markdown cites a section)."""

import re
from dataclasses import dataclass
from pathlib import Path

_HEADING = re.compile(r"^#{1,6}\s+(.*\S)\s*$")


@dataclass(frozen=True)
class ParsedSection:
    section_title: str
    text: str


def parse_markdown(path: Path) -> list[ParsedSection]:
    """Split on headings. Text before the first heading is titled after the file, so it is
    still citable rather than being silently dropped."""
    sections: list[ParsedSection] = []
    title = path.stem
    body: list[str] = []

    def flush() -> None:
        text = "\n".join(body).strip()
        if text:
            sections.append(ParsedSection(section_title=title, text=text))

    for line in path.read_text(encoding="utf-8").splitlines():
        match = _HEADING.match(line)
        if match:
            flush()
            title = match.group(1)
            body = []
        else:
            body.append(line)
    flush()
    return sections
