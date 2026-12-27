"""Tests for saving raw downloads with their metadata records.

Each test uses pytest's ``tmp_path`` fixture: a fresh, empty folder that is
created for the test and never touches the real ``data/`` folder.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from local_labour_estimates.ingest.raw_store import (
    metadata_path,
    raw_exists,
    read_metadata,
    save_raw,
)

CONTENT = b"GEOGRAPHY_CODE,OBS_VALUE\nE06000005,5.7\n"
FIXED_TIME = datetime(2026, 12, 15, 9, 30, tzinfo=UTC)


def test_metadata_path_sits_beside_the_data_file() -> None:
    """The metadata file has the data file's name plus ``.meta.json``."""
    assert metadata_path(Path("data/raw/aps.csv")) == Path("data/raw/aps.csv.meta.json")


def test_save_raw_keeps_content_unchanged_and_records_metadata(tmp_path: Path) -> None:
    """The saved file is byte-for-byte what was downloaded, and its metadata describes it."""
    data_path = tmp_path / "nomis" / "aps.csv"

    metadata = save_raw(
        CONTENT,
        data_path,
        source_url="https://example.org/data.csv",
        row_count=1,
        details={"dataset_id": "NM_17_5"},
        retrieved_at=FIXED_TIME,
    )

    assert data_path.read_bytes() == CONTENT
    on_disk = json.loads(metadata_path(data_path).read_text(encoding="utf-8"))
    assert on_disk == metadata
    assert on_disk["retrieved_at"] == "2026-12-15T09:30:00+00:00"
    assert on_disk["row_count"] == 1
    assert on_disk["size_bytes"] == len(CONTENT)
    assert on_disk["sha256"] == hashlib.sha256(CONTENT).hexdigest()
    assert on_disk["details"] == {"dataset_id": "NM_17_5"}


def test_raw_exists_only_when_data_and_metadata_are_both_present(tmp_path: Path) -> None:
    """A data file without its metadata counts as an incomplete download."""
    data_path = tmp_path / "aps.csv"
    assert not raw_exists(data_path)

    save_raw(CONTENT, data_path, source_url="https://example.org", row_count=1)
    assert raw_exists(data_path)

    metadata_path(data_path).unlink()
    assert not raw_exists(data_path)


def test_saving_again_replaces_data_and_metadata(tmp_path: Path) -> None:
    """A refresh overwrites both files, so metadata always describes the current data."""
    data_path = tmp_path / "aps.csv"
    save_raw(b"old\n", data_path, source_url="https://example.org", row_count=0)

    save_raw(CONTENT, data_path, source_url="https://example.org", row_count=1)

    assert data_path.read_bytes() == CONTENT
    on_disk = json.loads(metadata_path(data_path).read_text(encoding="utf-8"))
    assert on_disk["sha256"] == hashlib.sha256(CONTENT).hexdigest()


def test_no_temporary_files_are_left_behind(tmp_path: Path) -> None:
    """Only the data file and its metadata remain after a successful save."""
    data_path = tmp_path / "aps.csv"

    save_raw(CONTENT, data_path, source_url="https://example.org", row_count=1)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["aps.csv", "aps.csv.meta.json"]


def test_timestamp_without_timezone_is_rejected(tmp_path: Path) -> None:
    """A naive timestamp is ambiguous, so it is refused rather than guessed."""
    with pytest.raises(ValueError, match="timezone-aware"):
        save_raw(
            CONTENT,
            tmp_path / "aps.csv",
            source_url="https://example.org",
            row_count=1,
            retrieved_at=datetime(2026, 12, 15, 9, 30),
        )


def test_read_metadata_returns_what_save_raw_wrote(tmp_path: Path) -> None:
    """Reading the record back gives exactly the metadata ``save_raw`` returned."""
    data_path = tmp_path / "aps.csv"
    written = save_raw(CONTENT, data_path, source_url="https://example.org", row_count=1)

    assert read_metadata(data_path) == written


def test_read_metadata_fails_when_the_download_never_finished(tmp_path: Path) -> None:
    """A data file without its metadata is incomplete, so reading it is an error."""
    data_path = tmp_path / "aps.csv"
    data_path.write_bytes(CONTENT)

    with pytest.raises(FileNotFoundError):
        read_metadata(data_path)
