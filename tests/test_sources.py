"""Tests that pin the download queries to their documented choices.

If one of these fails, a query has changed. That may be intended, but it is a
methodological change, so the reason should be recorded in the data notes.
"""

from pathlib import Path

import pytest

from local_labour_estimates.ingest.census import build_observations_url
from local_labour_estimates.ingest.nomis import build_data_url
from local_labour_estimates.ingest.sources import (
    APS_UNEMPLOYMENT,
    CENSUS_ECONOMIC_ACTIVITY,
    CENSUS_QUERIES,
    CLAIMANT_COUNT,
    MODEL_BASED_UNEMPLOYMENT,
    NOMIS_QUERIES,
    RAW_DATA_DIR,
    CensusQuery,
    NomisQuery,
    month_codes,
)


def test_aps_query_uses_april_2023_local_authorities_and_variable_83() -> None:
    """APS is on the same boundaries as the other Nomis sources."""
    assert APS_UNEMPLOYMENT.dataset_id == "NM_17_5"
    assert APS_UNEMPLOYMENT.params["geography"] == "TYPE424"
    assert APS_UNEMPLOYMENT.params["variable"] == 83


def test_aps_query_requests_fixed_periods_with_the_date_parameter() -> None:
    """Explicit period codes keep the download repeatable."""
    assert APS_UNEMPLOYMENT.params["date"] == "2021-03,2021-06,2021-09,2026-06"
    assert "time" not in APS_UNEMPLOYMENT.params


def test_aps_query_keeps_all_measures() -> None:
    """Filtering to the rate alone would blank about half the areas."""
    assert "measures" not in APS_UNEMPLOYMENT.params


def test_queries_cannot_be_changed_at_run_time() -> None:
    """Shared queries are read-only, so one caller cannot alter another's download."""
    with pytest.raises(TypeError):
        APS_UNEMPLOYMENT.params["geography"] = "TYPE432"  # type: ignore[index]


def test_query_path_is_inside_the_nomis_folder() -> None:
    """Raw Nomis files sit together under the raw data folder."""
    assert APS_UNEMPLOYMENT.path() == RAW_DATA_DIR / "nomis" / "aps_unemployment_rate.csv"
    assert APS_UNEMPLOYMENT.path(Path("elsewhere")) == Path(
        "elsewhere/nomis/aps_unemployment_rate.csv"
    )


@pytest.mark.parametrize("query", list(NOMIS_QUERIES.values()), ids=list(NOMIS_QUERIES))
def test_every_query_builds_a_valid_url(query: NomisQuery) -> None:
    """Each registered query passes the URL builder's checks."""
    url = build_data_url(query.dataset_id, query.params)

    assert url.startswith(
        f"https://www.nomisweb.co.uk/api/v01/dataset/{query.dataset_id}.data.csv?"
    )


# --- Claimant Count ----------------------------------------------------------


def test_claimant_query_matches_aps_boundaries_and_selects_all_people() -> None:
    """Same April 2023 local authorities as APS, all genders and ages 16+."""
    assert CLAIMANT_COUNT.dataset_id == "NM_162_1"
    assert CLAIMANT_COUNT.params["geography"] == APS_UNEMPLOYMENT.params["geography"]
    assert CLAIMANT_COUNT.params["gender"] == 0
    assert CLAIMANT_COUNT.params["age"] == 0
    assert CLAIMANT_COUNT.params["measure"] == "1,2,3"


def test_claimant_query_covers_every_month_of_the_aps_periods() -> None:
    """April 2020 to September 2021, and July 2025 to June 2026: 30 months."""
    months = str(CLAIMANT_COUNT.params["date"]).split(",")

    assert len(months) == 30
    assert months[0] == "2020-04"
    assert "2021-09" in months
    assert "2021-10" not in months
    assert months[-1] == "2026-06"


# --- month_codes -------------------------------------------------------------


def test_month_codes_includes_both_ends() -> None:
    """The first and last months are both in the list."""
    assert month_codes("2020-04", "2020-06") == "2020-04,2020-05,2020-06"


def test_month_codes_rolls_over_the_year_end() -> None:
    """December is followed by January of the next year."""
    assert month_codes("2020-11", "2021-02") == "2020-11,2020-12,2021-01,2021-02"


def test_month_codes_single_month() -> None:
    """A range of one month gives one code."""
    assert month_codes("2021-03", "2021-03") == "2021-03"


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2021-03", "2021-02"),
        ("2021-13", "2021-14"),
        ("March 2021", "2021-04"),
        ("2021", "2021-04"),
    ],
)
def test_month_codes_rejects_bad_input(start: str, end: str) -> None:
    """Reversed ranges and malformed months are refused."""
    with pytest.raises(ValueError):
        month_codes(start, end)


# --- ONS model-based estimates ----------------------------------------------


def test_model_based_query_matches_aps_boundaries_and_periods() -> None:
    """Every model-based estimate lines up with an APS direct estimate."""
    assert MODEL_BASED_UNEMPLOYMENT.dataset_id == "NM_127_1"
    assert MODEL_BASED_UNEMPLOYMENT.params["geography"] == APS_UNEMPLOYMENT.params["geography"]
    assert MODEL_BASED_UNEMPLOYMENT.params["date"] == APS_UNEMPLOYMENT.params["date"]


def test_model_based_query_keeps_count_rate_and_confidence() -> None:
    """Both items are requested and no measure is filtered out."""
    assert MODEL_BASED_UNEMPLOYMENT.params["item"] == "1,2"
    assert "measures" not in MODEL_BASED_UNEMPLOYMENT.params


def test_registry_lists_every_query_once() -> None:
    """Each query is reachable from the command line by a unique name."""
    assert sorted(NOMIS_QUERIES) == ["aps", "claimant", "model-based"]


# --- Census 2021 -------------------------------------------------------------


def test_census_query_uses_usual_residents_on_2023_local_authorities() -> None:
    """Usual residents on the April 2023 boundaries, so codes match the Nomis sources."""
    assert CENSUS_ECONOMIC_ACTIVITY.population_type == "UR"
    assert CENSUS_ECONOMIC_ACTIVITY.area_type == "ltla23"


def test_census_query_uses_the_12_category_economic_activity_variable() -> None:
    """The 12-category variable separates the unemployed and active full-time students."""
    assert CENSUS_ECONOMIC_ACTIVITY.dimensions == ("economic_activity_status_12a",)
    assert CENSUS_ECONOMIC_ACTIVITY.expected_categories == {"economic_activity_status_12a": 12}


def test_census_expected_categories_cannot_be_changed_at_run_time() -> None:
    """The expected counts are read-only, like the Nomis parameters."""
    with pytest.raises(TypeError):
        CENSUS_ECONOMIC_ACTIVITY.expected_categories["sex"] = 2  # type: ignore[index]


def test_census_query_path_is_inside_the_census_folder() -> None:
    """Raw Census files sit apart from the Nomis files, under the raw data folder."""
    assert CENSUS_ECONOMIC_ACTIVITY.path() == (
        RAW_DATA_DIR / "census" / "economic_activity_ltla23.json"
    )
    assert CENSUS_ECONOMIC_ACTIVITY.path(Path("elsewhere")) == Path(
        "elsewhere/census/economic_activity_ltla23.json"
    )


@pytest.mark.parametrize("query", list(CENSUS_QUERIES.values()), ids=list(CENSUS_QUERIES))
def test_every_census_query_builds_a_valid_url(query: CensusQuery) -> None:
    """Each registered Census query passes the URL builder's checks."""
    url = build_observations_url(query.population_type, query.area_type, query.dimensions)

    assert url.startswith(
        f"https://api.beta.ons.gov.uk/v1/population-types/{query.population_type}/"
        "census-observations?"
    )


def test_census_registry_lists_every_query_once() -> None:
    """The Census query is reachable from the command line by its name."""
    assert sorted(CENSUS_QUERIES) == ["census"]


def test_source_names_are_unique_across_registries() -> None:
    """No name is in both registries, so each command-line name means one source."""
    assert NOMIS_QUERIES.keys().isdisjoint(CENSUS_QUERIES)
