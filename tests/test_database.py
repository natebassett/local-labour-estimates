"""Tests for opening the project database and running transactions.

Each test uses a database in pytest's ``tmp_path`` or in memory, never the real one.
"""

from pathlib import Path

import duckdb
import pytest

from local_labour_estimates.database import DATABASE_PATH, connect, transaction


def test_default_database_is_a_duckdb_file_under_data() -> None:
    """The default path is relative and ends in .duckdb, so git ignores the file."""
    assert not DATABASE_PATH.is_absolute()
    assert DATABASE_PATH.parts[0] == "data"
    assert DATABASE_PATH.suffix == ".duckdb"


def test_connect_creates_missing_folders_and_the_file(tmp_path: Path) -> None:
    """Connecting to a path in folders that do not exist yet creates them."""
    path = tmp_path / "processed" / "nested" / "test.duckdb"

    with connect(path):
        pass

    assert path.is_file()


def test_tables_persist_between_connections(tmp_path: Path) -> None:
    """A table written through one connection is there for the next."""
    path = tmp_path / "test.duckdb"

    with connect(path) as con:
        con.execute("CREATE TABLE example AS SELECT 42 AS answer")
    with connect(path) as con:
        answer = con.execute("SELECT answer FROM example").fetchone()

    assert answer == (42,)


def _tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return the names of the tables in the database."""
    return [name for (name,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()]


def test_transaction_commits_when_the_block_succeeds() -> None:
    """Changes made inside a block that finishes are visible to other connections."""
    with duckdb.connect() as con:
        with transaction(con):
            con.execute("CREATE TABLE example AS SELECT 1 AS n")

        # cursor() opens a second connection, which sees only committed changes.
        assert _tables(con.cursor()) == ["example"]


def test_transaction_rolls_back_and_re_raises_when_the_block_fails() -> None:
    """Every change in a failing block is undone, and the error still reaches the caller."""
    with duckdb.connect() as con:
        con.execute("CREATE TABLE example AS SELECT 1 AS n")

        with pytest.raises(RuntimeError, match="stop"), transaction(con):
            con.execute("DROP TABLE example")
            con.execute("CREATE TABLE other AS SELECT 2 AS n")
            raise RuntimeError("stop")

        assert _tables(con) == ["example"]


def test_transaction_rolls_back_after_a_failed_statement() -> None:
    """A DuckDB error inside the block undoes the statements before it."""
    with duckdb.connect() as con:
        with pytest.raises(duckdb.ConversionException), transaction(con):
            con.execute("CREATE TABLE example AS SELECT 1 AS n")
            con.execute("SELECT CAST('x' AS INTEGER)")

        assert _tables(con) == []


def test_transaction_cannot_start_inside_another() -> None:
    """Nesting is refused, so an outer transaction is never committed early by an inner one."""
    with duckdb.connect() as con, transaction(con):
        with pytest.raises(duckdb.TransactionException):
            with transaction(con):
                pass
