"""Open the project's DuckDB database and run work on it in transactions.

All tables built from the raw files (staging tables now, the analysis mart
later) live in one local DuckDB file, so each pipeline step reads what the step
before it wrote. The file is rebuilt from the raw data, so it is never
committed: ``*.duckdb`` is git-ignored.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

# Default location of the database, relative to the project root, like
# RAW_DATA_DIR. Kept apart from data/raw/ because it is derived, not evidence.
DATABASE_PATH = Path("data/processed/local_labour.duckdb")


def connect(path: Path = DATABASE_PATH) -> duckdb.DuckDBPyConnection:
    """Open the project database, creating the file and its folder if needed.

    Args:
        path: Location of the database file.

    Returns:
        An open connection. Close it when finished, or use it in a ``with``
        block, so the file is released for other processes.
    """
    # DuckDB creates a missing database file, but not missing parent folders.
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(path)


@contextmanager
def transaction(con: duckdb.DuckDBPyConnection) -> Iterator[None]:
    """Run a ``with`` block in one transaction: all of its changes or none.

    Args:
        con: Open connection with no transaction in progress.

    Yields:
        Nothing; run statements on ``con`` inside the block.

    Raises:
        duckdb.TransactionException: If a transaction is already in progress.
    """
    con.begin()
    try:
        yield
    except BaseException:
        # Roll back explicitly: commit() after a failed statement also rolls
        # back, but silently.
        con.rollback()
        raise
    else:
        con.commit()
