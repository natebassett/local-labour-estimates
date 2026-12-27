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
rebuild. ``docs/pipeline.md`` describes every kept column.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import duckdb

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
class StagingTable:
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


STG_APS = StagingTable(
    name="stg_aps",
    query=APS_UNEMPLOYMENT,
    columns="""
        -- A 12-month period is coded by its last month: '2026-06' is
        -- July 2025 to June 2026.
        "DATE_CODE" AS period_code,
        "DATE_NAME" AS period_name,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        CAST("VARIABLE_CODE" AS INTEGER) AS variable_code,
        -- 20599 = the estimate itself (Nomis calls it "Variable"),
        -- 21001 = numerator, 21002 = denominator, 21003 = confidence.
        CAST("MEASURES" AS INTEGER) AS measure_code,
        "MEASURES_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=_FREE_FOR_PUBLICATION,
)

STG_CLAIMANT = StagingTable(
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

STG_MODEL_BASED = StagingTable(
    name="stg_model_based",
    query=MODEL_BASED_UNEMPLOYMENT,
    columns="""
        -- Same 12-month period codes as APS.
        "DATE_CODE" AS period_code,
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
STAGING_TABLES: tuple[StagingTable, ...] = (STG_APS, STG_CLAIMANT, STG_MODEL_BASED)


def stage_table(con: duckdb.DuckDBPyConnection, table: StagingTable, csv_path: Path) -> int:
    """Rebuild one staging table from its raw file, completely or not at all.

    The whole rebuild runs in one transaction. If any step or check fails, it
    is rolled back, so the table keeps its previous contents and no half-built
    table is left behind.

    Args:
        con: Open database connection, with no transaction in progress.
        table: Which staging table to build.
        csv_path: The raw CSV file, with its metadata file beside it.

    Returns:
        The number of rows loaded.

    Raises:
        FileNotFoundError: If the file or its metadata is missing, which means
            the download never finished.
        ValueError: If a fixed column holds another value, or the row count
            differs from the one recorded at download.
        duckdb.Error: If the file is malformed, lacks a column, or holds a
            value that cannot be converted.
    """
    if not raw_exists(csv_path):
        raise FileNotFoundError(
            f"No complete download at {csv_path}. Run `lle download {table.query.name}` first."
        )
    expected_rows = read_metadata(csv_path)["row_count"]

    # Table and column names cannot be passed as parameters, so they are
    # written into the SQL. They come only from the definitions in this
    # module, never from input. The file path can contain any character, so it
    # is passed as a parameter (the ?) and never needs quoting.
    con.begin()
    try:
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE {_RAW_TABLE} AS
            SELECT * FROM read_csv(?, {_CSV_OPTIONS})
            """,
            [str(csv_path)],
        )
        _check_fixed_values(con, table.fixed_values, csv_path)
        con.execute(
            f"CREATE OR REPLACE TABLE {table.name} AS SELECT {table.columns} FROM {_RAW_TABLE}"
        )
        con.execute(f"DROP TABLE {_RAW_TABLE}")

        loaded_rows = con.execute(f"SELECT count(*) FROM {table.name}").fetchone()[0]
        if loaded_rows != expected_rows:
            raise ValueError(
                f"{table.name}: loaded {loaded_rows} rows, but the metadata for "
                f"{csv_path.name} records {expected_rows}."
            )
        con.commit()
    except BaseException:
        # Undo everything since begin(), including on Ctrl+C. Committing after
        # a failed statement would also roll back, but silently.
        con.rollback()
        raise

    logger.info("%s: %d rows from %s", table.name, loaded_rows, csv_path)
    return loaded_rows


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


def stage_aps(con: duckdb.DuckDBPyConnection, csv_path: Path) -> int:
    """Rebuild ``stg_aps`` from the raw APS file.

    Checks and errors are as for ``stage_table``.

    Args:
        con: Open database connection, with no transaction in progress.
        csv_path: The raw APS CSV, for example
            ``data/raw/nomis/aps_unemployment_rate.csv``.

    Returns:
        The number of rows loaded.
    """
    return stage_table(con, STG_APS, csv_path)


def stage_claimant(con: duckdb.DuckDBPyConnection, csv_path: Path) -> int:
    """Rebuild ``stg_claimant`` from the raw Claimant Count file.

    Checks and errors are as for ``stage_table``.

    Args:
        con: Open database connection, with no transaction in progress.
        csv_path: The raw Claimant Count CSV, for example
            ``data/raw/nomis/claimant_count.csv``.

    Returns:
        The number of rows loaded.
    """
    return stage_table(con, STG_CLAIMANT, csv_path)


def stage_model_based(con: duckdb.DuckDBPyConnection, csv_path: Path) -> int:
    """Rebuild ``stg_model_based`` from the raw ONS model-based estimates file.

    Checks and errors are as for ``stage_table``.

    Args:
        con: Open database connection, with no transaction in progress.
        csv_path: The raw model-based CSV, for example
            ``data/raw/nomis/model_based_unemployment.csv``.

    Returns:
        The number of rows loaded.
    """
    return stage_table(con, STG_MODEL_BASED, csv_path)


def stage_nomis(con: duckdb.DuckDBPyConnection, data_dir: Path = RAW_DATA_DIR) -> dict[str, int]:
    """Rebuild every Nomis staging table from the raw files.

    Each table is rebuilt in its own transaction. If one fails, the tables
    built before it keep their new contents; it and later tables keep their
    previous ones.

    Args:
        con: Open database connection, with no transaction in progress.
        data_dir: Root folder for raw data, the same one ``lle download`` uses.

    Returns:
        Rows loaded by table name, for example ``{"stg_aps": 5600, ...}``.

    Raises:
        FileNotFoundError: If a raw file's download never finished.
        ValueError: If a file fails its fixed-value or row-count check.
        duckdb.Error: If a file is malformed or holds an unconvertible value.
    """
    return {
        table.name: stage_table(con, table, table.query.path(data_dir)) for table in STAGING_TABLES
    }
