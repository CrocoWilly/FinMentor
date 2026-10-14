"""PDF text and table extraction with pdfplumber.

pdfplumber is MIT. PyMuPDF extracts slightly better but is AGPL, which would force this
repo — which is going public as a portfolio artifact — to be AGPL too (design doc 7.2).
Extraction quality on the real corpus was measured and is adequate (Epic 5 spec section 14).
"""

from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

import pdfplumber

PDF_PARSER_NAME = "pdfplumber"


def pdf_parser_version() -> str:
    return version("pdfplumber")


@dataclass(frozen=True)
class ParsedPage:
    page_number: int
    text: str
    # Raw cell grids. Serialising them is chunking's job, so this module stays a pure
    # reader and the degenerate-detection rule lives in one place.
    tables: list[list[list[str | None]]]


def parse_pdf(path: Path) -> list[ParsedPage]:
    """One ParsedPage per page, in order. Pages with no text layer come back empty rather
    than raising — a scanned page is a normal occurrence, not a failure of the document."""
    pages: list[ParsedPage] = []
    with pdfplumber.open(path) as pdf:
        for index, page in enumerate(pdf.pages, start=1):
            tables = [t.extract() for t in page.find_tables()]
            pages.append(
                ParsedPage(
                    page_number=index,
                    text=(page.extract_text() or "").strip(),
                    tables=[t for t in tables if t],
                )
            )
    return pages
