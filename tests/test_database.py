"""Tests for opening the project database.

Each test uses a database inside pytest's ``tmp_path``, never the real one.
"""

from pathlib import Path

from local_labour_estimates.database import DATABASE_PATH, connect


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
