"""Open the project's DuckDB database and run work on it in transactions.

Every pipeline table lives in one local, git-ignored DuckDB file, rebuilt from
the raw data. See docs/pipeline.md, sections 2 and 5.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

# Relative to the project root, like RAW_DATA_DIR.
DATABASE_PATH = Path("data/processed/local_labour.duckdb")


def connect(path: Path = DATABASE_PATH) -> duckdb.DuckDBPyConnection:
    """Open the project database, creating the file and its folder if needed.

    Args:
        path: Location of the database file.

    Returns:
        An open connection. Close it, or use it in a ``with`` block, when done.
    """
    # DuckDB creates a missing file, but not missing folders.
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
        # Explicit, because commit() after a failed statement rolls back silently.
        con.rollback()
        raise
    else:
        con.commit()
