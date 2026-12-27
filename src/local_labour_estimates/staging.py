"""Load the raw Nomis files into typed DuckDB staging tables.

Staging is the first cleaned layer of the pipeline. Each raw file becomes one
table with snake_case column names and proper types, and nothing else changes:
every row is kept, no value is adjusted, and a value Nomis left blank stays
missing (NULL), never zero. Later steps query these tables instead of parsing
the CSV files again.

Each rebuild reads the raw file as it is now and replaces the table, so running
staging twice gives the same result. A bad file fails loudly instead of loading
quietly wrong data:

- Every value is converted with ``CAST``, which raises an error on a malformed
  value, where ``TRY_CAST`` would turn it into NULL without a word.
- Columns left out because every row should hold one value (for example
  Claimant Count gender, which the query fixes) are checked to hold only it.
- The table's row count must equal the row count recorded at download.

Columns left out were checked on the December 2026 downloads. Each one is a
Nomis internal ID or label that repeats a kept code (for example ``GEOGRAPHY``
and ``DATE``), a display descriptor (``*_TYPE``, ``*_TYPECODE``,
``*_SORTORDER``), a record locator (``URN``, ``RECORD_OFFSET``,
``RECORD_COUNT``), or a column whose single allowed value is checked on every
rebuild. ``docs/pipeline.md`` describes every kept column, and section 6 lists
the values staging lets through.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import duckdb

from local_labour_estimates.database import transaction
from local_labour_estimates.ingest.raw_store import raw_exists, read_metadata
from local_labour_estimates.ingest.sources import (
    APS_UNEMPLOYMENT,
    CLAIMANT_COUNT,
    MODEL_BASED_UNEMPLOYMENT,
    RAW_DATA_DIR,
    NomisQuery,
)

logger = logging.getLogger(__name__)

# How DuckDB reads every raw Nomis CSV. The format is written out rather than
# detected. Left to detect where the data starts, DuckDB read a file with one
# over-long row as if it started at that row, and returned no rows and no
# error. With skip = 0 and a fixed dialect, a row with too many or too few
# fields is an error. Every column is read as text and converted in each
# table's column list below. A blank field, which is how Nomis writes a value
# it does not publish, is read as NULL.
_CSV_OPTIONS = (
    "header = true, delim = ',', quote = '\"', escape = '\"', skip = 0, "
    "nullstr = '', all_varchar = true"
)

# The text copy of the raw file that each table is built from. It is a
# temporary table, private to the connection, and dropped once used.
_RAW_TABLE = "raw_csv"

# OBS_CONF says whether a value may be published; "F" means free for
# publication. Every row of all three December 2026 downloads is "F", so the
# column is left out, and the check stops a value that is not free to publish
# from reaching published results unnoticed.
_FREE_FOR_PUBLICATION: Mapping[str, str] = MappingProxyType({"OBS_CONF": "F"})


@dataclass(frozen=True)
class NomisStagingTable:
    """How one raw Nomis file is turned into one staging table.

    Attributes:
        name: Table name in the database, for example ``"stg_aps"``.
        query: The download the raw file comes from. It gives the file's
            default path and the command that fetches it.
        columns: SQL column list that renames and converts the raw columns.
            Raw columns are quoted upper case; staging columns are snake_case.
        fixed_values: Raw columns left out of the table because every row must
            hold one value, mapped to that value. They are written out here,
            not read from the query, so changing the query makes staging fail
            until this definition is updated to match.
    """

    name: str
    query: NomisQuery
    columns: str
    fixed_values: Mapping[str, str]


STG_APS = NomisStagingTable(
    name="stg_aps",
    query=APS_UNEMPLOYMENT,
    columns="""
        -- Nomis codes a 12-month period by its last month ('2026-06' is July
        -- 2025 to June 2026). period_end is that month's first day, matching
        -- stg_claimant.month, and strptime fails on any other shape.
        CAST(strptime("DATE_CODE", '%Y-%m') AS DATE) AS period_end,
        "DATE_NAME" AS period_name,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        -- 20599 = the estimate itself (Nomis calls it "Variable"),
        -- 21001 = numerator, 21002 = denominator, 21003 = confidence.
        CAST("MEASURES" AS INTEGER) AS measure_code,
        "MEASURES_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=MappingProxyType(
        {
            # Variable 83, unemployment rate aged 16+: the one the query asks for.
            "VARIABLE": "83",
            **_FREE_FOR_PUBLICATION,
        }
    ),
)

STG_CLAIMANT = NomisStagingTable(
    name="stg_claimant",
    query=CLAIMANT_COUNT,
    columns="""
        -- A month such as '2020-04' becomes the date of its first day.
        -- strptime raises an error on any other shape, such as '2020-04-15'.
        CAST(strptime("DATE_CODE", '%Y-%m') AS DATE) AS month,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        -- 1 = claimant count, 2 = as a proportion of residents aged 16-64,
        -- 3 = as a proportion of economically active residents aged 16+.
        CAST("MEASURE_CODE" AS INTEGER) AS measure_code,
        "MEASURE_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=MappingProxyType(
        {
            # All genders, all ages 16+, and the value rather than a percent:
            # the slice the query asks for (see ingest/sources.py).
            "GENDER": "0",
            "AGE": "0",
            "MEASURES": "20100",
            **_FREE_FOR_PUBLICATION,
        }
    ),
)

STG_MODEL_BASED = NomisStagingTable(
    name="stg_model_based",
    query=MODEL_BASED_UNEMPLOYMENT,
    columns="""
        -- Same period dates as stg_aps.
        CAST(strptime("DATE_CODE", '%Y-%m') AS DATE) AS period_end,
        "DATE_NAME" AS period_name,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        -- 1 = unemployment count, 2 = unemployment rate (both model based).
        CAST("ITEM_CODE" AS INTEGER) AS item_code,
        "ITEM_NAME" AS item_name,
        -- 20100 = the estimate, 20701 = its confidence.
        CAST("MEASURES" AS INTEGER) AS measure_code,
        "MEASURES_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=_FREE_FOR_PUBLICATION,
)

# Every Nomis staging table, in the order they are built.
NOMIS_STAGING_TABLES: tuple[NomisStagingTable, ...] = (STG_APS, STG_CLAIMANT, STG_MODEL_BASED)


def stage_table(con: duckdb.DuckDBPyConnection, table: NomisStagingTable, csv_path: Path) -> int:
    """Rebuild one staging table from its raw file, completely or not at all.

    Args:
        con: Open database connection, with no transaction in progress.
        table: Which staging table to build.
        csv_path: The raw CSV file, with its metadata file beside it.

    Returns:
        The number of rows loaded.

    Raises:
        FileNotFoundError: If the download is missing or never finished.
        ValueError: If a fixed column holds another value, or the row count
            differs from the one recorded at download.
        duckdb.Error: If the file is malformed, lacks a column, or holds a
            value that cannot be converted.
    """
    return _stage(con, [(table, csv_path)])[table.name]


def stage_nomis(con: duckdb.DuckDBPyConnection, data_dir: Path = RAW_DATA_DIR) -> dict[str, int]:
    """Rebuild every Nomis staging table from the raw files, all or none.

    One transaction covers all three tables, so they always come from the
    same set of downloads.

    Args:
        con: Open database connection, with no transaction in progress.
        data_dir: Root folder for raw data, the same one ``lle download`` uses.

    Returns:
        Rows loaded by table name, for example ``{"stg_aps": 5600, ...}``.

    Raises:
        FileNotFoundError: If any download is missing or never finished; the
            message lists every ``lle download`` command needed.
        ValueError: If a file fails its fixed-value or row-count check.
        duckdb.Error: If a file is malformed or holds an unconvertible value.
    """
    return _stage(con, [(table, table.query.path(data_dir)) for table in NOMIS_STAGING_TABLES])


def check_row_count(con: duckdb.DuckDBPyConnection, table_name: str, data_path: Path) -> int:
    """Return a table's row count, checked against its raw file's metadata.

    Args:
        con: Open database connection.
        table_name: Name of a table the pipeline built from ``data_path``.
        data_path: The raw file, with its metadata file beside it.

    Returns:
        The number of rows in the table.

    Raises:
        ValueError: If the count differs from the ``row_count`` in the metadata.
    """
    loaded_rows = con.execute(f"SELECT count(*) FROM {table_name}").fetchone()[0]
    expected_rows = read_metadata(data_path)["row_count"]
    if loaded_rows != expected_rows:
        raise ValueError(
            f"{table_name}: loaded {loaded_rows} rows, but the metadata for "
            f"{data_path.name} records {expected_rows}."
        )
    return loaded_rows


def _stage(
    con: duckdb.DuckDBPyConnection, sources: Sequence[tuple[NomisStagingTable, Path]]
) -> dict[str, int]:
    """Rebuild each table from its raw file, all in one transaction.

    Args:
        con: Open database connection, with no transaction in progress.
        sources: Each table with the raw file to build it from.

    Returns:
        Rows loaded by table name.

    Raises:
        FileNotFoundError: Before anything changes, if any download is missing.
    """
    missing = [
        f"lle download {table.query.name} ({path})"
        for table, path in sources
        if not raw_exists(path)
    ]
    if missing:
        raise FileNotFoundError("Missing or unfinished downloads. Run first: " + "; ".join(missing))

    with transaction(con):
        counts = {table.name: _build_table(con, table, path) for table, path in sources}

    for table, path in sources:
        logger.info("%s: %d rows from %s", table.name, counts[table.name], path)
    return counts


def _build_table(con: duckdb.DuckDBPyConnection, table: NomisStagingTable, csv_path: Path) -> int:
    """Replace one staging table with the contents of its raw file.

    Callers run this inside ``transaction``, so a failure leaves the previous
    table in place.

    Args:
        con: Open database connection, inside a transaction.
        table: Which staging table to build.
        csv_path: The raw CSV file, with its metadata file beside it.

    Returns:
        The number of rows loaded.
    """
    # Names come only from this module's definitions; the path, which can hold
    # any character, is a bound parameter.
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE {_RAW_TABLE} AS
        SELECT * FROM read_csv(?, {_CSV_OPTIONS})
        """,
        [str(csv_path)],
    )
    _check_fixed_values(con, table.fixed_values, csv_path)
    con.execute(f"CREATE OR REPLACE TABLE {table.name} AS SELECT {table.columns} FROM {_RAW_TABLE}")
    con.execute(f"DROP TABLE {_RAW_TABLE}")
    return check_row_count(con, table.name, csv_path)


def _check_fixed_values(
    con: duckdb.DuckDBPyConnection, fixed_values: Mapping[str, str], csv_path: Path
) -> None:
    """Check that each column left out of staging holds only its fixed value.

    Args:
        con: Connection holding the text copy of the raw file.
        fixed_values: Raw column names mapped to the one value each must hold.
        csv_path: The raw file, named in the error message.

    Raises:
        ValueError: If a column holds any other value, including a blank.
    """
    for column, expected in fixed_values.items():
        # IS DISTINCT FROM, unlike <>, also catches blanks: NULL <> '0' is
        # NULL, which WHERE treats as false.
        unexpected = con.execute(
            f"""
            SELECT DISTINCT "{column}" FROM {_RAW_TABLE}
            WHERE "{column}" IS DISTINCT FROM ?
            ORDER BY 1
            """,
            [expected],
        ).fetchall()
        if unexpected:
            found = ", ".join(repr(value) for (value,) in unexpected)
            raise ValueError(
                f"{csv_path.name}: column {column} must always be {expected!r}, but it also "
                f"holds {found}. The query or the source has changed; update staging to match."
            )
