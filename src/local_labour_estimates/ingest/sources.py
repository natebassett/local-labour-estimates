"""The exact queries used to download each source.

Each source is described as data (a ``NomisQuery`` or a ``CensusQuery``)
rather than as code, so adding a source means adding one definition here. Every
choice in a query is a methodological decision, so each one is explained beside
it, with the date it was checked against the live API.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

# Default location of raw downloads, relative to the project root. The folder
# is git-ignored, so raw data is never committed.
RAW_DATA_DIR = Path("data/raw")


@dataclass(frozen=True)
class NomisQuery:
    """One Nomis download: which dataset, which slice of it, and where it is saved.

    Attributes:
        name: Short identifier used on the command line, for example ``"aps"``.
        dataset_id: Nomis dataset ID, for example ``"NM_17_5"``.
        params: Query parameters selecting the slice of the dataset.
        filename: Name of the raw CSV file inside ``<data dir>/nomis/``.
        description: One line saying what the file contains.
    """

    name: str
    dataset_id: str
    params: Mapping[str, str | int]
    filename: str
    description: str

    def path(self, data_dir: Path = RAW_DATA_DIR) -> Path:
        """Return where this query's raw CSV is saved.

        Args:
            data_dir: Root folder for raw data.

        Returns:
            The file path, for example ``data/raw/nomis/aps_unemployment_rate.csv``.
        """
        return data_dir / "nomis" / self.filename


@dataclass(frozen=True)
class CensusQuery:
    """One Census 2021 table from the ONS API, and where it is saved.

    A Census table counts people for every combination of an area and the
    categories of one or more variables, so it is chosen by population, area
    type and variables rather than by a dataset ID.

    Attributes:
        name: Short identifier used on the command line, for example ``"census"``.
        population_type: Who is counted, for example ``"UR"`` (all usual residents).
        area_type: Which areas, for example ``"ltla23"`` (2023 local authorities).
        dimensions: Variables to cross-tabulate, in order, for example
            ``("economic_activity_status_12a",)``.
        expected_categories: Number of categories each dimension must have,
            by dimension ID, so a category missing from every area is caught.
        filename: Name of the raw JSON file inside ``<data dir>/census/``.
        description: One line saying what the file contains.
    """

    name: str
    population_type: str
    area_type: str
    dimensions: tuple[str, ...]
    expected_categories: Mapping[str, int]
    filename: str
    description: str

    def path(self, data_dir: Path = RAW_DATA_DIR) -> Path:
        """Return where this query's raw JSON is saved.

        Args:
            data_dir: Root folder for raw data.

        Returns:
            The file path, for example ``data/raw/census/economic_activity_ltla23.json``.
        """
        return data_dir / "census" / self.filename


def month_codes(start: str, end: str) -> str:
    """List every month from ``start`` to ``end``, inclusive, as Nomis date codes.

    Writing the months out keeps the request explicit and repeatable, without a
    hand-typed list of dozens of codes.

    Args:
        start: First month, as ``"YYYY-MM"``, for example ``"2020-04"``.
        end: Last month, as ``"YYYY-MM"``.

    Returns:
        Comma-separated codes, for example ``"2020-04,2020-05,2020-06"``.

    Raises:
        ValueError: If a month is malformed or ``end`` is before ``start``.
    """
    try:
        year, month = (int(part) for part in start.split("-"))
        end_year, end_month = (int(part) for part in end.split("-"))
    except ValueError as error:
        raise ValueError(f"Months must look like '2020-04', got {start!r} and {end!r}.") from error
    if not (1 <= month <= 12 and 1 <= end_month <= 12):
        raise ValueError(f"Month number out of range in {start!r} or {end!r}.")
    if (end_year, end_month) < (year, month):
        raise ValueError(f"End month {end!r} is before start month {start!r}.")

    codes = []
    while (year, month) <= (end_year, end_month):
        codes.append(f"{year:04d}-{month:02d}")
        # Step to the next month, rolling December over into January.
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return ",".join(codes)


# Annual Population Survey: ILO unemployment rate, aged 16 and over.
# Checked against the live API on 19 December 2026.
APS_UNEMPLOYMENT = NomisQuery(
    name="aps",
    dataset_id="NM_17_5",
    # MappingProxyType is a read-only view, so the shared query cannot be
    # changed by accident while the program runs.
    params=MappingProxyType(
        {
            # Local authorities, district / unitary, on April 2023 boundaries:
            # 350 areas in England, Wales and Scotland. Claimant Count and the
            # ONS model-based estimates use the same boundaries, so the three
            # sources line up without re-mapping.
            "geography": "TYPE424",
            # Variable 83: "Unemployment rate - aged 16+".
            "variable": 83,
            # Three 12-month periods around Census day (21 March 2021), so the
            # pairing with the Census can be chosen later, plus the latest
            # period. Codes are explicit, not "latest", so the same request
            # always returns the same periods. Uses "date", not "time": "time"
            # reads a pair of values as a range of every period between them.
            "date": "2021-03,2021-06,2021-09,2026-06",
            # No "measures" filter: all four measures (rate, numerator,
            # denominator, confidence) are kept. Asking for the rate alone
            # blanks the rate for areas whose confidence interval is
            # unreliable, which is about half of them.
        }
    ),
    filename="aps_unemployment_rate.csv",
    description="APS unemployment rate 16+, all local authorities (April 2023), four periods.",
)

# Claimant Count: people claiming unemployment-related benefits. It comes from
# administrative records, so it has no sampling error, which makes it the
# model's main covariate. Checked against the live API on 19 December 2026.
CLAIMANT_COUNT = NomisQuery(
    name="claimant",
    dataset_id="NM_162_1",
    params=MappingProxyType(
        {
            # Same April 2023 boundaries as APS. This geography also covers
            # Northern Ireland (361 areas in all); those areas are kept in the
            # raw file and handled in the geography match.
            "geography": "TYPE424",
            # 0 = all genders, 0 = all ages 16+.
            "gender": 0,
            "age": 0,
            # 1 = claimant count; 2 = as a proportion of residents aged 16-64;
            # 3 = as a proportion of economically active residents aged 16+.
            # Measure 3 has the same denominator as the unemployment rate.
            "measure": "1,2,3",
            # 20100 = value. The alternative, 20301 (percent), was blank for
            # every area and measure when checked, so it adds nothing.
            "measures": 20100,
            # Every month covered by the four APS periods: April 2020 to
            # September 2021, and July 2025 to June 2026. How months are
            # combined to match a 12-month APS period is decided later.
            "date": month_codes("2020-04", "2021-09") + "," + month_codes("2025-07", "2026-06"),
        }
    ),
    filename="claimant_count.csv",
    description="Claimant Count and rates, all local authorities (April 2023), monthly.",
)

# ONS model-based estimates of unemployment: ONS's own small-area estimates,
# the comparator for this project's estimates. Checked against the live API on
# 26 December 2026.
MODEL_BASED_UNEMPLOYMENT = NomisQuery(
    name="model-based",
    dataset_id="NM_127_1",
    params=MappingProxyType(
        {
            # Same April 2023 boundaries as APS: 350 areas in England, Wales
            # and Scotland (Great Britain only).
            "geography": "TYPE424",
            # 1 = unemployment count, 2 = unemployment rate (both model based).
            "item": "1,2",
            # The same four 12-month periods as APS, so each model-based
            # estimate has a matching direct estimate.
            "date": APS_UNEMPLOYMENT.params["date"],
            # No "measures" filter: both value and confidence are kept.
        }
    ),
    filename="model_based_unemployment.csv",
    description="ONS model-based unemployment count and rate, all local authorities (April 2023).",
)

# Every Nomis query, by name, for the command line.
NOMIS_QUERIES: Mapping[str, NomisQuery] = MappingProxyType(
    {query.name: query for query in (APS_UNEMPLOYMENT, CLAIMANT_COUNT, MODEL_BASED_UNEMPLOYMENT)}
)

# Census 2021: economic activity of usual residents, the benchmark for the
# Census validation. England and Wales only, as Scotland held its census in
# 2022. Checked against the live ONS API on 27 December 2026.
CENSUS_ECONOMIC_ACTIVITY = CensusQuery(
    name="census",
    # All usual residents, the main Census population base. Economic activity
    # applies from age 16; the "Does not apply" category holds exactly the
    # residents aged 15 and under (checked by cross-tabulating with age).
    population_type="UR",
    # 2023 lower tier local authorities: 318 areas (England 296, Wales 22), on
    # the same April 2023 boundaries as the Nomis queries, so the codes match
    # without re-mapping. "ltla" (331 areas) has the boundaries from before
    # the April 2023 reorganisations.
    area_type="ltla23",
    # Economic activity status, 12 categories. It counts the unemployed and
    # keeps economically active full-time students separate, so the rate can
    # be worked out with or without them. "activity_last_week" gives the same
    # totals without the student split, and its 3-category version only
    # splits employed from not employed, which gives no unemployment rate.
    dimensions=("economic_activity_status_12a",),
    expected_categories=MappingProxyType({"economic_activity_status_12a": 12}),
    filename="economic_activity_ltla23.json",
    description="Census 2021 economic activity (12 categories), local authorities (April 2023).",
)

# Every Census query, by name, for the command line.
CENSUS_QUERIES: Mapping[str, CensusQuery] = MappingProxyType(
    {query.name: query for query in (CENSUS_ECONOMIC_ACTIVITY,)}
)
