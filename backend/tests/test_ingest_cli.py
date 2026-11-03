"""The CLI's own logic: path collection and exit codes. The pipeline itself is tested in
test_ingestion_service.py — this covers only what the terminal layer adds."""

from pathlib import Path

import pytest

from scripts.ingest import collect_paths


def test_collects_a_single_file(tmp_path: Path):
    path = tmp_path / "a.md"
    path.write_text("# x\n內容。\n", encoding="utf-8")
    assert collect_paths(files=[path], directory=None) == [path]


def test_collects_supported_files_from_a_directory_sorted(tmp_path: Path):
    (tmp_path / "b.md").write_text("x", encoding="utf-8")
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "notes.txt").write_text("ignored", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.md").write_text("x", encoding="utf-8")

    found = collect_paths(files=None, directory=tmp_path)
    # Sorted for a reproducible ingestion order; recurses; ignores unsupported types.
    assert [p.name for p in found] == ["a.pdf", "b.md", "c.md"]


def test_missing_file_is_reported_not_silently_skipped(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        collect_paths(files=[tmp_path / "nope.md"], directory=None)


def test_empty_directory_gives_no_paths(tmp_path: Path):
    assert collect_paths(files=None, directory=tmp_path) == []
