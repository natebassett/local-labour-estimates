"""Save downloaded files exactly as received, with a metadata record beside each.

Raw files are the project's evidence: every later number should be traceable
back to one of them. So they are never edited after saving, and each one gets a
JSON metadata file recording where it came from, when, and a checksum that
proves the file has not changed since.

A download counts as complete only when its metadata file exists. The data file
is written first and the metadata last, so an interrupted download is never
mistaken for a finished one.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

METADATA_SUFFIX = ".meta.json"


def metadata_path(data_path: Path) -> Path:
    """Return the path of the metadata file that belongs to a raw data file.

    Args:
        data_path: Path of the raw data file, for example ``data/raw/nomis/aps.csv``.

    Returns:
        The same path with ``.meta.json`` appended, for example
        ``data/raw/nomis/aps.csv.meta.json``.
    """
    return data_path.with_name(data_path.name + METADATA_SUFFIX)


def raw_exists(data_path: Path) -> bool:
    """Report whether a complete download is already saved at this path.

    Used to skip downloads that have already been done, so re-running the
    pipeline does not send the same requests again.

    Args:
        data_path: Path of the raw data file.

    Returns:
        True only if both the data file and its metadata file exist.
    """
    return data_path.is_file() and metadata_path(data_path).is_file()


def read_metadata(data_path: Path) -> dict[str, Any]:
    """Read the metadata record saved beside a raw data file.

    Args:
        data_path: Path of the raw data file, not of its metadata file.

    Returns:
        The metadata exactly as ``save_raw`` wrote it.

    Raises:
        FileNotFoundError: If there is no metadata file, which means the
            download never finished.
    """
    return json.loads(metadata_path(data_path).read_text(encoding="utf-8"))


def save_raw(
    content: bytes,
    data_path: Path,
    *,
    source_url: str,
    row_count: int,
    details: Mapping[str, Any] | None = None,
    retrieved_at: datetime | None = None,
) -> dict[str, Any]:
    """Save a downloaded file unchanged and write its metadata record.

    Args:
        content: The file exactly as received from the source.
        data_path: Where to save it. Parent folders are created if needed.
        source_url: The full request URL, so the download can be repeated.
            Must not contain keys or personal details.
        row_count: Number of data rows, excluding the header, for later checks.
        details: Source-specific facts worth recording, such as the dataset ID.
        retrieved_at: When the download happened, timezone-aware. Defaults to
            now in UTC; tests pass a fixed time so results are predictable.

    Returns:
        The metadata that was written.

    Raises:
        ValueError: If ``retrieved_at`` has no timezone, which would make the
            timestamp ambiguous.
    """
    if retrieved_at is None:
        retrieved_at = datetime.now(UTC)
    elif retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware, for example datetime.now(UTC).")

    data_path.parent.mkdir(parents=True, exist_ok=True)

    # On a refresh, remove the old metadata first. If the process stops between
    # writing the new data and the new metadata, the file then reads as
    # incomplete, instead of new data being described by old metadata.
    metadata_path(data_path).unlink(missing_ok=True)

    _write_atomically(data_path, content)

    metadata: dict[str, Any] = {
        "file": data_path.name,
        "source_url": source_url,
        "retrieved_at": retrieved_at.astimezone(UTC).isoformat(timespec="seconds"),
        "row_count": row_count,
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "details": dict(details or {}),
    }
    metadata_text = json.dumps(metadata, indent=2) + "\n"
    _write_atomically(metadata_path(data_path), metadata_text.encode("utf-8"))
    return metadata


def _write_atomically(path: Path, content: bytes) -> None:
    """Write a file so it is either fully written or not there at all.

    The content goes to a temporary file first, which is then renamed over the
    target. A rename is a single step on the same drive, so a crash mid-write
    leaves at most a stray ``.tmp`` file, never a half-written target.

    Args:
        path: Final location of the file.
        content: Bytes to write.
    """
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_bytes(content)
    os.replace(temporary_path, path)
