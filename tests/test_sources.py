"""Tests that pin the download queries to their documented choices.

If one of these fails, a query has changed. That may be intended, but it is a
methodological change, so the reason should be recorded in the data notes.
"""

from pathlib import Path

import pytest

from local_labour_estimates.ingest.nomis import build_data_url
from local_labour_estimates.ingest.sources import (
    APS_UNEMPLOYMENT,
    NOMIS_QUERIES,
    RAW_DATA_DIR,
    NomisQuery,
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
