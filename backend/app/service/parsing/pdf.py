"""PDF text and table extraction with pdfplumber.

pdfplumber is MIT. PyMuPDF extracts slightly better but is AGPL, which would force this
repo — which is going public as a portfolio artifact — to be AGPL too (design doc 7.2).
Extraction quality on the real corpus was measured and is adequate (Epic 5 spec section 14).
"""

from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

import pdfplumber

from app.service.chunking import is_degenerate

PDF_PARSER_NAME = "pdfplumber"


def pdf_parser_version() -> str:
    return version("pdfplumber")


Bbox = tuple[float, float, float, float]


def _clamp_bbox(box: Bbox, page: Bbox) -> Bbox | None:
    """Trim a table's bbox to the page, or None if it does not overlap.

    find_tables() can report a box a fraction outside the MediaBox — measured on the real
    corpus, a table ending at y=540.66 on a 540-high page — and outside_bbox rejects any
    box not fully inside its parent.
    """
    x0 = max(box[0], page[0])
    top = max(box[1], page[1])
    x1 = min(box[2], page[2])
    bottom = min(box[3], page[3])
    if x1 <= x0 or bottom <= top:
        return None
    return (x0, top, x1, bottom)


@dataclass(frozen=True)
class ParsedPage:
    page_number: int
    text: str
    # Raw cell grids. Serialising them is chunking's job, so this module stays a pure
    # reader and the degenerate-detection rule lives in one place.
    tables: list[list[list[str | None]]]


def parse_pdf(path: Path) -> list[ParsedPage]:
    """One ParsedPage per page, in order. Pages with no text layer come back empty rather
    than raising — a scanned page is a normal occurrence, not a failure of the document.

    `text` is extracted from outside the area of every real table, so a table's cells are
    stored once (as a table chunk) rather than twice (ADR-0013). A *degenerate* detection is
    deliberately left in `text`: find_tables() boxed prose, and that prose is the page.
    """
    pages: list[ParsedPage] = []
    with pdfplumber.open(path) as pdf:
        for index, page in enumerate(pdf.pages, start=1):
            grids: list[list[list[str | None]]] = []
            region = page
            for table in page.find_tables():
                grid = table.extract()
                if not grid or is_degenerate(grid):
                    continue
                grids.append(grid)
                box = _clamp_bbox(table.bbox, page.bbox)
                if box is not None:
                    region = region.outside_bbox(box)
            pages.append(
                ParsedPage(
                    page_number=index,
                    text=(region.extract_text() or "").strip(),
                    tables=grids,
                )
            )
    return pages
