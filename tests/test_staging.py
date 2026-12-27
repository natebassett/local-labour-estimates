"""Tests for loading raw Nomis files into DuckDB staging tables.

Every test writes small fixture CSVs into pytest's ``tmp_path`` with the real
Nomis header and quoting, and saves them with ``save_raw`` so they carry
metadata like a real download. Every fixture row is a real row from the
December 2026 downloads; a test that needs a bad or unusual value changes one
field of a real row. Nothing reads the real data folder.
"""

import csv
import io
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import duckdb
import pytest

from local_labour_estimates.ingest.raw_store import metadata_path, save_raw
from local_labour_estimates.ingest.sources import (
    APS_UNEMPLOYMENT,
    CLAIMANT_COUNT,
    MODEL_BASED_UNEMPLOYMENT,
)
from local_labour_estimates.staging import (
    NOMIS_STAGING_TABLES,
    STG_APS,
    STG_CLAIMANT,
    STG_MODEL_BASED,
    NomisStagingTable,
    check_row_count,
    stage_nomis,
    stage_table,
)

# One fixture row: column name to value. Text is str and numbers are int or
# float, so the fixture writer can quote them the way Nomis does; None is a
# blank field.
Row = dict[str, str | int | float | None]

_DARLINGTON: Row = {
    "GEOGRAPHY": "1778384901",
    "GEOGRAPHY_NAME": "Darlington",
    "GEOGRAPHY_CODE": "E06000005",
    "GEOGRAPHY_TYPE": "local authorities: district / unitary (as of April 2023)",
    "GEOGRAPHY_TYPECODE": 424,
    "GEOGRAPHY_SORTORDER": 4,
}

_LATEST_PERIOD: Row = {
    "DATE": "2026-06",
    "DATE_NAME": "Jul 2025-Jun 2026",
    "DATE_CODE": "2026-06",
    "DATE_TYPE": "date",
    "DATE_TYPECODE": 0,
    "DATE_SORTORDER": 3,
}

_PUBLISHED: Row = {
    "OBS_STATUS": "A",
    "OBS_STATUS_NAME": "Normal Value",
    "OBS_CONF": "F",
    "OBS_CONF_NAME": "Free (free for publication)",
}

# Status names exactly as Nomis gives them, for every status in the real files.
STATUS_NAMES = {
    "B": "These figures are suppressed as statistically unreliable",
    "F": "Estimate and confidence interval not available since the group sample size is "
    "zero or disclosive (0-2)",
    "G": "Estimate and confidence interval unreliable since the group sample size is small (3-9)",
    "H": "Estimate is less than 500",
    "Q": "These figures are missing.",
}

APS_RATE: Row = {
    **_LATEST_PERIOD,
    **_DARLINGTON,
    "VARIABLE": "83",
    "VARIABLE_NAME": "Unemployment rate - aged 16+",
    "VARIABLE_CODE": "83",
    "VARIABLE_TYPE": "variable",
    "VARIABLE_TYPECODE": 0,
    "VARIABLE_SORTORDER": 0,
    "MEASURES": "20599",
    "MEASURES_NAME": "Variable",
    "OBS_VALUE": 5.7,
    **_PUBLISHED,
    "URN": "Nm-17d5d32422e0d1778384901d16b4d20599",
    "RECORD_OFFSET": 4216,
    "RECORD_COUNT": 5600,
}

CLAIMANT_COUNT_ROW: Row = {
    **_LATEST_PERIOD,
    "DATE_NAME": "June 2026",
    "DATE_SORTORDER": 29,
    **_DARLINGTON,
    "GENDER": "0",
    "GENDER_NAME": "Total",
    "GENDER_CODE": "0",
    "GENDER_TYPE": "Sex",
    "GENDER_TYPECODE": 1000,
    "GENDER_SORTORDER": 0,
    "AGE": "0",
    "AGE_NAME": "All categories: Age 16+",
    "AGE_CODE": "0",
    "AGE_TYPE": "Ageband",
    "AGE_TYPECODE": 2000,
    "AGE_SORTORDER": 0,
    "MEASURE": "1",
    "MEASURE_NAME": "Claimant count",
    "MEASURE_CODE": "1",
    "MEASURE_TYPE": "measures",
    "MEASURE_TYPECODE": 1000,
    "MEASURE_SORTORDER": 0,
    "MEASURES": "20100",
    "MEASURES_NAME": "Value",
    "OBS_VALUE": 2440,
    **_PUBLISHED,
    "URN": "Nm-162d1d32422e1d1778384901d0d0d0d1d20100",
    "RECORD_OFFSET": 31419,
    "RECORD_COUNT": 32490,
}

CLAIMANT_RATE: Row = {
    **CLAIMANT_COUNT_ROW,
    "MEASURE": "3",
    "MEASURE_NAME": "Claimants as a proportion of economically active residents aged 16+",
    "MEASURE_CODE": "3",
    "MEASURE_SORTORDER": 2,
    "OBS_VALUE": 4.6,
    "URN": "Nm-162d1d32422e1d1778384901d0d0d0d3d20100",
    "RECORD_OFFSET": 31421,
}

MODEL_BASED_RATE: Row = {
    **_LATEST_PERIOD,
    **_DARLINGTON,
    "ITEM": "2",
    "ITEM_NAME": "Unemployment rate (model based)",
    "ITEM_CODE": "2",
    "ITEM_TYPE": "item",
    "ITEM_TYPECODE": 0,
    "ITEM_SORTORDER": 1,
    "MEASURES": "20100",
    "MEASURES_NAME": "Value",
    "OBS_VALUE": 5.3,
    **_PUBLISHED,
    "URN": "Nm-127d1d32422e0d1778384901d2d20100",
    "RECORD_OFFSET": 4218,
    "RECORD_COUNT": 5600,
}


def _blank(row: Row, status: str) -> Row:
    """Return a copy of ``row`` whose value Nomis left blank, with the given status."""
    return {**row, "OBS_VALUE": None, "OBS_STATUS": status, "OBS_STATUS_NAME": STATUS_NAMES[status]}


def _area(nomis_id: str, code: str, name: str, sort_order: int) -> Row:
    """Return the geography fields Nomis gives one local authority."""
    return {
        "GEOGRAPHY": nomis_id,
        "GEOGRAPHY_NAME": name,
        "GEOGRAPHY_CODE": code,
        "GEOGRAPHY_SORTORDER": sort_order,
    }


def _record(urn: str, offset: int) -> Row:
    """Return the record locator fields of one Nomis row."""
    return {"URN": urn, "RECORD_OFFSET": offset}


_APS_CONFIDENCE = {"MEASURES": "21003", "MEASURES_NAME": "Confidence"}
_MODEL_BASED_CONFIDENCE = {"MEASURES": "20701", "MEASURES_NAME": "Confidence"}

# Darlington's published values, then real blanks from the same period.
APS_ROWS = [
    APS_RATE,
    {
        **APS_RATE,
        "MEASURES": "21001",
        "MEASURES_NAME": "Numerator",
        "OBS_VALUE": 3000,
        **_record("Nm-17d5d32422e0d1778384901d16b4d21001", 4217),
    },
    {
        **APS_RATE,
        "MEASURES": "21002",
        "MEASURES_NAME": "Denominator",
        "OBS_VALUE": 52700,
        **_record("Nm-17d5d32422e0d1778384901d16b4d21002", 4218),
    },
    {
        **APS_RATE,
        **_APS_CONFIDENCE,
        "OBS_VALUE": 2.2,
        **_record("Nm-17d5d32422e0d1778384901d16b4d21003", 4219),
    },
    _blank(
        {
            **APS_RATE,
            **_area("1778384942", "E06000049", "Cheshire East", 16),
            **_APS_CONFIDENCE,
            **_record("Nm-17d5d32422e0d1778384942d16b4d21003", 4267),
        },
        "G",
    ),
    _blank(
        {
            **APS_RATE,
            **_area("1778384913", "E06000017", "Rutland", 64),
            **_record("Nm-17d5d32422e0d1778384913d16b4d20599", 4456),
        },
        "F",
    ),
    _blank(
        {
            **APS_RATE,
            **_area("1778384946", "E06000053", "Isles of Scilly", 277),
            **_record("Nm-17d5d32422e0d1778384946d16b4d20599", 5308),
        },
        "Q",
    ),
]

CLAIMANT_ROWS = [
    CLAIMANT_COUNT_ROW,
    CLAIMANT_RATE,
    {
        **CLAIMANT_COUNT_ROW,
        "DATE": "2020-04",
        "DATE_NAME": "April 2020",
        "DATE_CODE": "2020-04",
        "DATE_SORTORDER": 0,
        "OBS_VALUE": 4565,
        **_record("Nm-162d1d32324e1d1778384901d0d0d0d1d20100", 12),
    },
    _blank(
        {
            **CLAIMANT_RATE,
            **_area("1778384946", "E06000053", "Isles of Scilly", 277),
            **_record("Nm-162d1d32422e1d1778384946d0d0d0d3d20100", 32240),
        },
        "Q",
    ),
]

MODEL_BASED_ROWS = [
    MODEL_BASED_RATE,
    {
        **MODEL_BASED_RATE,
        **_MODEL_BASED_CONFIDENCE,
        "OBS_VALUE": 1.3,
        **_record("Nm-127d1d32422e0d1778384901d2d20701", 4219),
    },
    _blank(
        {
            **MODEL_BASED_RATE,
            **_area("1778384941", "E06000047", "County Durham", 5),
            **_MODEL_BASED_CONFIDENCE,
            **_record("Nm-127d1d32422e0d1778384941d2d20701", 4223),
        },
        "Q",
    ),
]


# Fixture rows for each staging table, by table name.
FIXTURE_ROWS = {
    "stg_aps": APS_ROWS,
    "stg_claimant": CLAIMANT_ROWS,
    "stg_model_based": MODEL_BASED_ROWS,
}


def _write_raw(path: Path, rows: list[Row], *, row_count: int | None = None) -> Path:
    """Save rows as a raw Nomis CSV with its metadata, as a real download would be.

    Args:
        path: Where to save the CSV.
        rows: Data rows. The first row's keys give the header.
        row_count: Row count to record in the metadata. Defaults to the true
            count; tests of the count check pass a wrong one.

    Returns:
        ``path``, so a test can write and use a file in one line.
    """
    buffer = io.StringIO()
    # QUOTE_STRINGS quotes text but not numbers, and writes None as an empty,
    # unquoted field: the same format Nomis uses.
    writer = csv.writer(buffer, quoting=csv.QUOTE_STRINGS, lineterminator="\n")
    writer.writerow(rows[0])
    writer.writerows(row.values() for row in rows)
    save_raw(
        buffer.getvalue().encode("utf-8"),
        path,
        source_url="https://example.org/test.csv",
        row_count=len(rows) if row_count is None else row_count,
    )
    return path


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    """Give each test an empty in-memory database, closed afterwards."""
    with duckdb.connect() as connection:
        yield connection


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """Write all three fixture files where ``lle download`` would save them."""
    _write_raw(APS_UNEMPLOYMENT.path(tmp_path), APS_ROWS)
    _write_raw(CLAIMANT_COUNT.path(tmp_path), CLAIMANT_ROWS)
    _write_raw(MODEL_BASED_UNEMPLOYMENT.path(tmp_path), MODEL_BASED_ROWS)
    return tmp_path


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[tuple]:
    """Run a query and return all its rows."""
    return con.execute(sql).fetchall()


# --- Table shape --------------------------------------------------------------

EXPECTED_COLUMNS = {
    "stg_aps": [
        ("period_end", "DATE"),
        ("period_name", "VARCHAR"),
        ("area_code", "VARCHAR"),
        ("area_name", "VARCHAR"),
        ("measure_code", "INTEGER"),
        ("measure_name", "VARCHAR"),
        ("value", "DOUBLE"),
        ("status", "VARCHAR"),
        ("status_name", "VARCHAR"),
    ],
    "stg_claimant": [
        ("month", "DATE"),
        ("area_code", "VARCHAR"),
        ("area_name", "VARCHAR"),
        ("measure_code", "INTEGER"),
        ("measure_name", "VARCHAR"),
        ("value", "DOUBLE"),
        ("status", "VARCHAR"),
        ("status_name", "VARCHAR"),
    ],
    "stg_model_based": [
        ("period_end", "DATE"),
        ("period_name", "VARCHAR"),
        ("area_code", "VARCHAR"),
        ("area_name", "VARCHAR"),
        ("item_code", "INTEGER"),
        ("item_name", "VARCHAR"),
        ("measure_code", "INTEGER"),
        ("measure_name", "VARCHAR"),
        ("value", "DOUBLE"),
        ("status", "VARCHAR"),
        ("status_name", "VARCHAR"),
    ],
}


@pytest.mark.parametrize(
    "table", NOMIS_STAGING_TABLES, ids=[table.name for table in NOMIS_STAGING_TABLES]
)
def test_tables_have_snake_case_columns_and_types(
    con: duckdb.DuckDBPyConnection, data_dir: Path, table: NomisStagingTable
) -> None:
    """Each table has exactly the documented columns, in order, with their types."""
    stage_nomis(con, data_dir)

    columns = _rows(con, f"SELECT column_name, column_type FROM (DESCRIBE {table.name})")

    assert columns == EXPECTED_COLUMNS[table.name]


def test_only_the_staging_tables_are_left(con: duckdb.DuckDBPyConnection, data_dir: Path) -> None:
    """The text copy of each raw file is dropped once its table is built."""
    stage_nomis(con, data_dir)

    tables = _rows(con, "SELECT table_name FROM duckdb_tables() ORDER BY table_name")

    assert tables == [("stg_aps",), ("stg_claimant",), ("stg_model_based",)]


# --- Values -------------------------------------------------------------------


def test_aps_values_are_renamed_and_typed(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    """Darlington's latest published APS measures come through unchanged."""
    stage_table(con, STG_APS, _write_raw(tmp_path / "aps.csv", APS_ROWS))

    rows = _rows(con, "SELECT * FROM stg_aps WHERE area_code = 'E06000005' ORDER BY measure_code")

    period_and_area = (date(2026, 6, 1), "Jul 2025-Jun 2026", "E06000005", "Darlington")
    published = ("A", "Normal Value")
    assert rows == [
        (*period_and_area, 20599, "Variable", 5.7, *published),
        (*period_and_area, 21001, "Numerator", 3000.0, *published),
        (*period_and_area, 21002, "Denominator", 52700.0, *published),
        (*period_and_area, 21003, "Confidence", 2.2, *published),
    ]


def test_claimant_values_are_renamed_and_typed(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """Darlington's June 2026 claimant count comes through unchanged."""
    stage_table(con, STG_CLAIMANT, _write_raw(tmp_path / "claimant.csv", CLAIMANT_ROWS))

    row = con.execute(
        "SELECT * FROM stg_claimant WHERE month = DATE '2026-06-01' AND measure_code = 1"
    ).fetchone()

    assert row == (
        date(2026, 6, 1),
        "E06000005",
        "Darlington",
        1,
        "Claimant count",
        2440.0,
        "A",
        "Normal Value",
    )


def test_model_based_values_are_renamed_and_typed(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """Darlington's latest model-based rate and its confidence come through unchanged."""
    stage_table(con, STG_MODEL_BASED, _write_raw(tmp_path / "model.csv", MODEL_BASED_ROWS))

    rows = _rows(
        con,
        "SELECT item_code, item_name, measure_code, measure_name, value FROM stg_model_based "
        "WHERE area_code = 'E06000005' ORDER BY measure_code",
    )

    rate = (2, "Unemployment rate (model based)")
    assert rows == [(*rate, 20100, "Value", 5.3), (*rate, 20701, "Confidence", 1.3)]


def test_claimant_month_is_the_first_day_of_the_month(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """A month code such as '2020-04' becomes the date 1 April 2020."""
    stage_table(con, STG_CLAIMANT, _write_raw(tmp_path / "claimant.csv", CLAIMANT_ROWS))

    months = _rows(con, "SELECT DISTINCT month FROM stg_claimant ORDER BY month")

    assert months == [(date(2020, 4, 1),), (date(2026, 6, 1),)]


@pytest.mark.parametrize("status", sorted(STATUS_NAMES))
def test_blank_values_become_null_and_keep_their_status(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, status: str
) -> None:
    """A value Nomis left blank is NULL, never zero, and its status says why."""
    stage_table(con, STG_APS, _write_raw(tmp_path / "aps.csv", [_blank(APS_RATE, status)]))

    row = con.execute("SELECT value, status, status_name FROM stg_aps").fetchone()

    assert row == (None, status, STATUS_NAMES[status])


def test_mixed_file_keeps_values_and_blanks_become_null(
    con: duckdb.DuckDBPyConnection, data_dir: Path
) -> None:
    """In files mixing published and blank values, only the blanks become NULL."""
    stage_nomis(con, data_dir)

    counts = _rows(
        con,
        """
        SELECT 'stg_aps', status, count(*), count(value) FROM stg_aps GROUP BY ALL
        UNION ALL
        SELECT 'stg_claimant', status, count(*), count(value) FROM stg_claimant GROUP BY ALL
        UNION ALL
        SELECT 'stg_model_based', status, count(*), count(value) FROM stg_model_based GROUP BY ALL
        ORDER BY ALL
        """,
    )

    # count(value) counts only non-NULL values.
    assert counts == [
        ("stg_aps", "A", 4, 4),
        ("stg_aps", "F", 1, 0),
        ("stg_aps", "G", 1, 0),
        ("stg_aps", "Q", 1, 0),
        ("stg_claimant", "A", 3, 3),
        ("stg_claimant", "Q", 1, 0),
        ("stg_model_based", "A", 2, 2),
        ("stg_model_based", "Q", 1, 0),
    ]


# --- Bad files fail loudly ----------------------------------------------------


def test_malformed_value_fails_instead_of_becoming_null(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """A value that is not a number is an error, not a silent NULL."""
    path = _write_raw(tmp_path / "aps.csv", [{**APS_RATE, "OBS_VALUE": "n/a"}])

    with pytest.raises(duckdb.ConversionException, match="n/a"):
        stage_table(con, STG_APS, path)


@pytest.mark.parametrize(
    "table", NOMIS_STAGING_TABLES, ids=[table.name for table in NOMIS_STAGING_TABLES]
)
def test_malformed_period_or_month_fails(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, table: NomisStagingTable
) -> None:
    """A date code that is not shaped like '2020-04' is an error."""
    row = {**FIXTURE_ROWS[table.name][0], "DATE_CODE": "2020-04-15"}
    path = _write_raw(tmp_path / "raw.csv", [row])

    with pytest.raises(duckdb.InvalidInputException, match="2020-04-15"):
        stage_table(con, table, path)


def test_missing_column_fails(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    """A file without one of the expected columns is an error."""
    row = {name: value for name, value in APS_RATE.items() if name != "OBS_STATUS_NAME"}
    path = _write_raw(tmp_path / "aps.csv", [row])

    with pytest.raises(duckdb.BinderException, match="OBS_STATUS_NAME"):
        stage_table(con, STG_APS, path)


@pytest.mark.parametrize("too_many", [True, False], ids=["one field too many", "one too few"])
def test_row_with_the_wrong_number_of_fields_fails(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, too_many: bool
) -> None:
    """A row that does not fit the header is an error, never a reason to skip lines."""
    path = _write_raw(tmp_path / "aps.csv", APS_ROWS)
    header, *rows = path.read_bytes().splitlines()
    last = rows[-1] + b',"extra"' if too_many else rows[-1].rsplit(b",", 1)[0]
    path.write_bytes(b"\n".join([header, *rows[:-1], last]) + b"\n")

    with pytest.raises(duckdb.InvalidInputException):
        stage_table(con, STG_APS, path)


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        (STG_APS, "VARIABLE", "84"),
        (STG_CLAIMANT, "GENDER", "1"),
        (STG_CLAIMANT, "AGE", "22"),
        (STG_CLAIMANT, "MEASURES", "20301"),
        (STG_MODEL_BASED, "OBS_CONF", None),
    ],
    ids=lambda param: param.name if isinstance(param, NomisStagingTable) else str(param),
)
def test_fixed_column_with_another_value_fails(
    con: duckdb.DuckDBPyConnection,
    tmp_path: Path,
    table: NomisStagingTable,
    column: str,
    value: str | None,
) -> None:
    """A column left out of staging must hold only its one allowed value, in every row."""
    rows = FIXTURE_ROWS[table.name]
    path = _write_raw(tmp_path / "raw.csv", [*rows, {**rows[0], column: value}])

    with pytest.raises(ValueError, match=f"column {column} must always be"):
        stage_table(con, table, path)


def test_row_count_differing_from_metadata_fails(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """The error names the table and both counts."""
    path = _write_raw(tmp_path / "aps.csv", APS_ROWS, row_count=99)

    with pytest.raises(ValueError, match=r"stg_aps: loaded 7 rows, .* records 99"):
        stage_table(con, STG_APS, path)


def test_incomplete_download_is_refused(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    """A raw file without its metadata never finished downloading, so it is not loaded."""
    path = _write_raw(tmp_path / "aps.csv", APS_ROWS)
    metadata_path(path).unlink()

    with pytest.raises(FileNotFoundError, match="lle download aps"):
        stage_table(con, STG_APS, path)


# --- Rebuilds -----------------------------------------------------------------


def test_running_twice_replaces_rather_than_appends(
    con: duckdb.DuckDBPyConnection, data_dir: Path
) -> None:
    """A second run gives the same rows, not twice as many."""
    first_counts = stage_nomis(con, data_dir)
    first_rows = _rows(con, "SELECT * FROM stg_aps")

    second_counts = stage_nomis(con, data_dir)

    assert second_counts == first_counts
    assert _rows(con, "SELECT * FROM stg_aps") == first_rows


def test_rebuild_reflects_the_current_raw_file(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """After a refreshed download, the table holds the new rows and none of the old."""
    path = tmp_path / "aps.csv"
    stage_table(con, STG_APS, _write_raw(path, APS_ROWS))

    stage_table(con, STG_APS, _write_raw(path, [APS_RATE]))

    assert _rows(con, "SELECT measure_name, value FROM stg_aps") == [("Variable", 5.7)]


def test_failed_rebuild_keeps_the_previous_table(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """If a rebuild fails a check, the table still holds the last good load."""
    good = _write_raw(tmp_path / "good" / "aps.csv", APS_ROWS)
    stage_table(con, STG_APS, good)
    before = _rows(con, "SELECT * FROM stg_aps")

    bad = _write_raw(tmp_path / "bad" / "aps.csv", APS_ROWS[:2], row_count=99)
    with pytest.raises(ValueError):
        stage_table(con, STG_APS, bad)

    assert _rows(con, "SELECT * FROM stg_aps") == before


def test_stage_nomis_returns_row_counts_by_table(
    con: duckdb.DuckDBPyConnection, data_dir: Path
) -> None:
    """Every table is built from the file ``lle download`` saves, and its count reported."""
    assert stage_nomis(con, data_dir) == {
        "stg_aps": len(APS_ROWS),
        "stg_claimant": len(CLAIMANT_ROWS),
        "stg_model_based": len(MODEL_BASED_ROWS),
    }


def test_stage_nomis_changes_no_table_when_one_file_fails(
    con: duckdb.DuckDBPyConnection, data_dir: Path
) -> None:
    """All three tables come from the same downloads: one bad file rolls back the others."""
    stage_nomis(con, data_dir)
    before = {
        table.name: _rows(con, f"SELECT * FROM {table.name}") for table in NOMIS_STAGING_TABLES
    }

    # APS is built first and would succeed; the model-based file, built last, fails.
    _write_raw(APS_UNEMPLOYMENT.path(data_dir), [APS_RATE])
    _write_raw(MODEL_BASED_UNEMPLOYMENT.path(data_dir), MODEL_BASED_ROWS, row_count=99)
    with pytest.raises(ValueError, match="stg_model_based"):
        stage_nomis(con, data_dir)

    after = {
        table.name: _rows(con, f"SELECT * FROM {table.name}") for table in NOMIS_STAGING_TABLES
    }
    assert after == before


def test_stage_nomis_lists_every_missing_download(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """One error names every download still needed, and no table is built."""
    _write_raw(APS_UNEMPLOYMENT.path(tmp_path), APS_ROWS)

    with pytest.raises(FileNotFoundError) as error:
        stage_nomis(con, tmp_path)

    message = str(error.value)
    assert "lle download claimant" in message
    assert "lle download model-based" in message
    assert "lle download aps" not in message
    assert _rows(con, "SELECT table_name FROM duckdb_tables()") == []


def test_check_row_count_returns_the_count_when_it_matches(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """A table whose count matches its metadata passes and reports that count."""
    path = _write_raw(tmp_path / "aps.csv", APS_ROWS)
    con.execute("CREATE TABLE example AS SELECT * FROM range(7)")

    assert check_row_count(con, "example", path) == 7


def test_path_with_spaces_and_quotes_is_read(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """The file path is passed to DuckDB as a parameter, so no character breaks the SQL."""
    path = _write_raw(tmp_path / "it's a [raw] folder" / "aps.csv", APS_ROWS)

    assert stage_table(con, STG_APS, path) == len(APS_ROWS)
