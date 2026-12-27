"""Load the raw Nomis files into typed DuckDB staging tables.

Each raw file becomes one table with snake_case columns and proper types; every
row is kept and blanks stay NULL. Columns, checks and known limits are described
in docs/pipeline.md.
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

# Written out, not detected, so a malformed row fails. See pipeline.md, section 5.
_CSV_OPTIONS = (
    "header = true, delim = ',', quote = '\"', escape = '\"', skip = 0, "
    "nullstr = '', all_varchar = true"
)

# Temporary text copy of the raw file being staged.
_RAW_TABLE = "raw_csv"

# "F" means free for publication. See pipeline.md, section 4.
_FREE_FOR_PUBLICATION: Mapping[str, str] = MappingProxyType({"OBS_CONF": "F"})


@dataclass(frozen=True)
class NomisStagingTable:
    """How one raw Nomis file becomes one staging table.

    Attributes:
        name: Table name, for example ``"stg_aps"``.
        query: The download the raw file comes from.
        columns: SQL select list that renames and casts the raw columns.
        fixed_values: Raw columns left out because every row must hold one
            value, mapped to that value.
    """

    name: str
    query: NomisQuery
    columns: str
    fixed_values: Mapping[str, str]


# Column meanings and codes: pipeline.md, section 3.
STG_APS = NomisStagingTable(
    name="stg_aps",
    query=APS_UNEMPLOYMENT,
    columns="""
        -- First day of the period's last month, like stg_claimant.month.
        CAST(strptime("DATE_CODE", '%Y-%m') AS DATE) AS period_end,
        "DATE_NAME" AS period_name,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        CAST("MEASURES" AS INTEGER) AS measure_code,
        "MEASURES_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=MappingProxyType(
        {
            # Unemployment rate aged 16+, as the query asks.
            "VARIABLE": "83",
            **_FREE_FOR_PUBLICATION,
        }
    ),
)

STG_CLAIMANT = NomisStagingTable(
    name="stg_claimant",
    query=CLAIMANT_COUNT,
    columns="""
        CAST(strptime("DATE_CODE", '%Y-%m') AS DATE) AS month,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        CAST("MEASURE_CODE" AS INTEGER) AS measure_code,
        "MEASURE_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=MappingProxyType(
        {
            # All genders, all ages 16+, values not percents, as the query asks.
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
        CAST(strptime("DATE_CODE", '%Y-%m') AS DATE) AS period_end,
        "DATE_NAME" AS period_name,
        "GEOGRAPHY_CODE" AS area_code,
        "GEOGRAPHY_NAME" AS area_name,
        CAST("ITEM_CODE" AS INTEGER) AS item_code,
        "ITEM_NAME" AS item_name,
        CAST("MEASURES" AS INTEGER) AS measure_code,
        "MEASURES_NAME" AS measure_name,
        CAST("OBS_VALUE" AS DOUBLE) AS value,
        "OBS_STATUS" AS status,
        "OBS_STATUS_NAME" AS status_name
    """,
    fixed_values=_FREE_FOR_PUBLICATION,
)

# Every Nomis staging table, in build order.
NOMIS_STAGING_TABLES: tuple[NomisStagingTable, ...] = (STG_APS, STG_CLAIMANT, STG_MODEL_BASED)


def stage_table(con: duckdb.DuckDBPyConnection, table: NomisStagingTable, csv_path: Path) -> int:
    """Rebuild one staging table from its raw file, completely or not at all.

    Args:
        con: Open connection with no transaction in progress.
        table: The staging table to build.
        csv_path: The raw CSV, with its metadata file beside it.

    Returns:
        The number of rows loaded.

    Raises:
        FileNotFoundError: If the download is missing or unfinished.
        ValueError: If a fixed-value or row-count check fails.
        duckdb.Error: If the file is malformed or a value cannot be cast.
    """
    return _stage(con, [(table, csv_path)])[table.name]


def stage_nomis(con: duckdb.DuckDBPyConnection, data_dir: Path = RAW_DATA_DIR) -> dict[str, int]:
    """Rebuild every Nomis staging table in one transaction, so all or none change.

    Args:
        con: Open connection with no transaction in progress.
        data_dir: Root folder for raw data, as used by ``lle download``.

    Returns:
        Rows loaded by table name, for example ``{"stg_aps": 5600, ...}``.

    Raises:
        FileNotFoundError: If any download is missing; lists each one needed.
        ValueError: If a fixed-value or row-count check fails.
        duckdb.Error: If a file is malformed or a value cannot be cast.
    """
    return _stage(con, [(table, table.query.path(data_dir)) for table in NOMIS_STAGING_TABLES])


def check_row_count(con: duckdb.DuckDBPyConnection, table_name: str, data_path: Path) -> int:
    """Return a table's row count, checked against its raw file's metadata.

    Args:
        con: Open connection.
        table_name: A table the pipeline built from ``data_path``.
        data_path: The raw file, with its metadata file beside it.

    Returns:
        The number of rows in the table.

    Raises:
        ValueError: If the count differs from the metadata's ``row_count``.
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
    """Check every download exists, then build each table in one transaction.

    Args:
        con: Open connection with no transaction in progress.
        sources: Each table with the raw file to build it from.

    Returns:
        Rows loaded by table name.

    Raises:
        FileNotFoundError: Before any change, if any download is missing.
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
    """Replace one staging table with its raw file's contents. Run inside ``transaction``.

    Args:
        con: Open connection, inside a transaction.
        table: The staging table to build.
        csv_path: The raw CSV, with its metadata file beside it.

    Returns:
        The number of rows loaded.
    """
    # Names come only from this module; the path is a bound parameter.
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
    """Raise if a column left out of staging holds anything but its fixed value.

    Args:
        con: Connection holding the raw text table.
        fixed_values: Raw column names mapped to the one value each must hold.
        csv_path: The raw file, named in the error.

    Raises:
        ValueError: If a column holds another value or a blank.
    """
    for column, expected in fixed_values.items():
        # IS DISTINCT FROM also catches blanks, which <> would skip.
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
