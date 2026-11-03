"""Knowledge-base ingestion CLI (ADR-0006).

Ingestion is a foreground script, not an HTTP endpoint: on a stateless host the container
can be recycled mid-task, leaving documents stuck in `processing` with no retry, and the
fix for that is a job queue nobody needs for a single operator. All the logic lives in
DocumentIngestionService, so exposing an endpoint later is a thin route layer.

Run from backend/:
    uv run python -m scripts.ingest --dir ../knowledge
    uv run python -m scripts.ingest --file ../knowledge/note5.pdf --reindex
"""

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import engine
from app.providers.embedding_factory import build_embedding_provider
from app.service.ingestion_service import DocumentIngestionService

SUPPORTED_SUFFIXES = (".pdf", ".md", ".markdown")


def collect_paths(*, files: list[Path] | None, directory: Path | None) -> list[Path]:
    """Explicit files are taken as given; a directory is searched recursively for
    supported types. Sorted, so a run's order is reproducible."""
    if files:
        for path in files:
            if not path.is_file():
                raise FileNotFoundError(f"No such file: {path}")
        return list(files)
    if directory is None:
        return []
    found = [
        p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    ]
    return sorted(found, key=lambda p: p.name)


async def run(paths: list[Path], *, reindex: bool) -> int:
    """Ingest each path, printing one line per file. Returns a process exit code."""
    settings = get_settings()
    provider = build_embedding_provider(settings)
    failures = 0

    async with AsyncSession(engine, expire_on_commit=False) as session:
        service = DocumentIngestionService(session, provider, settings=settings)
        for path in paths:
            try:
                result = await service.ingest_file(path, reindex=reindex)
            except ValueError as exc:
                # Configuration errors (dimension mismatch, unsupported type) abort the
                # run: every remaining file would fail the same way.
                print(f"ABORT  {path.name}: {exc}")
                return 2
            marker = {"completed": "OK    ", "skipped": "SKIP  ", "failed": "FAIL  "}[result.status]
            print(f"{marker} {path.name}: {result.message}")
            if result.status == "failed":
                failures += 1

    print(f"\n{len(paths)} file(s), {failures} failed.")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest course material into the knowledge base.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, action="append", dest="files")
    source.add_argument("--dir", type=Path, dest="directory")
    parser.add_argument(
        "--reindex",
        action="store_true",
        help="Rebuild documents that are already ingested, bumping their version.",
    )
    args = parser.parse_args()

    paths = collect_paths(files=args.files, directory=args.directory)
    if not paths:
        print("Nothing to ingest.")
        return 0
    return asyncio.run(run(paths, reindex=args.reindex))


if __name__ == "__main__":
    sys.exit(main())
