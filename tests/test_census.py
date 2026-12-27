"""Tests for the Census 2021 client.

None of these tests call the real ONS API: a fake session returns a small,
hand-built table, so the tests are fast, repeatable and put no load on ONS.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

import pytest
import requests

from local_labour_estimates.ingest.census import (
    TableCounts,
    build_observations_url,
    download_census,
    fetch_observations,
)
from local_labour_estimates.ingest.http_common import REQUEST_TIMEOUT_SECONDS, USER_AGENT
from local_labour_estimates.ingest.raw_store import metadata_path

BASE = "https://api.beta.ons.gov.uk/v1/population-types"
DIMENSION = "economic_activity_status_12a"
# Marks a field to delete from a response, rather than set to a value.
MISSING = object()


# --- URL building ------------------------------------------------------------


def test_url_matches_the_documented_endpoint() -> None:
    """The URL names the population type in the path and the table in the query."""
    url = build_observations_url("UR", "ltla23", (DIMENSION,))

    assert url == f"{BASE}/UR/census-observations?area-type=ltla23&dimensions={DIMENSION}"


def test_dimensions_are_comma_separated_in_the_order_given() -> None:
    """Order is kept, because observations list their dimensions in that order."""
    url = build_observations_url("UR", "ltla23", ("sex", "resident_age_3a"))

    assert url.endswith("dimensions=sex,resident_age_3a")


@pytest.mark.parametrize("population_type", ["ur", "U R", "UR&x=1", "UR_", ""])
def test_malformed_population_type_is_rejected(population_type: str) -> None:
    """Population types must look like 'UR' or 'UR_HH'."""
    with pytest.raises(ValueError, match="Not a Census population type"):
        build_observations_url(population_type, "ltla23", (DIMENSION,))


@pytest.mark.parametrize("area_type", ["LTLA23", "ltla 23", "ltla23,E06000001", "23ltla", ""])
def test_malformed_area_type_is_rejected(area_type: str) -> None:
    """Area types must look like 'ltla23'; filtering to listed areas is not supported."""
    with pytest.raises(ValueError, match="Not a Census area type"):
        build_observations_url("UR", area_type, (DIMENSION,))


@pytest.mark.parametrize("dimension", ["Sex", "resident-age", "sex,age", "_sex", "a__b", ""])
def test_malformed_dimension_is_rejected(dimension: str) -> None:
    """Dimensions must be lower-case words joined by single underscores."""
    with pytest.raises(ValueError, match="Not a Census dimension"):
        build_observations_url("UR", "ltla23", (dimension,))


def test_at_least_one_dimension_is_required() -> None:
    """A table needs a variable to cross-tabulate."""
    with pytest.raises(ValueError, match="at least one dimension"):
        build_observations_url("UR", "ltla23", ())


def test_repeated_dimension_is_rejected() -> None:
    """Asking for the same variable twice is a mistake, not a bigger table."""
    with pytest.raises(ValueError, match="only once"):
        build_observations_url("UR", "ltla23", ("sex", "sex"))


def test_a_single_string_of_dimensions_is_rejected() -> None:
    """A string is not split into letters, the result of a missing tuple comma."""
    with pytest.raises(TypeError, match="sequence of names"):
        build_observations_url("UR", "ltla23", DIMENSION)


# --- Fake ONS API ------------------------------------------------------------


def make_table(areas: int = 3, categories: int = 4) -> dict[str, Any]:
    """Build a response body holding a complete grid of areas and categories."""
    observations = [
        {
            "dimensions": [
                {"dimension_id": "ltla23", "option_id": f"E{area:08d}", "option": f"Area {area}"},
                {"dimension_id": DIMENSION, "option_id": str(category), "option": "A category"},
            ],
            "observation": 100 * area + category,
        }
        for area in range(areas)
        for category in range(categories)
    ]
    return {
        "observations": observations,
        "links": {"self": {"href": "/population-types/UR/census-observations"}},
        "total_observations": len(observations),
        "blocked_areas": 0,
        "total_areas": areas,
        "areas_returned": areas,
    }


@dataclass
class FakeResponse:
    """Just enough of ``requests.Response`` for the client."""

    content: bytes
    status_code: int = 200

    def raise_for_status(self) -> None:
        """Raise like ``requests`` does for error statuses."""
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


@dataclass
class FakeCensusApi:
    """Returns one fixed response body, recording every request sent to it."""

    content: bytes
    status_code: int = 200
    requests_made: list[str] = field(default_factory=list)
    headers_sent: list[Mapping[str, str]] = field(default_factory=list)
    timeouts: list[float] = field(default_factory=list)

    @classmethod
    def serving(cls, body: Mapping[str, Any], status_code: int = 200) -> Self:
        """Create a fake that returns ``body`` encoded as JSON."""
        return cls(json.dumps(body).encode("utf-8"), status_code)

    def get(self, url: str, *, timeout: float, headers: Mapping[str, str]) -> FakeResponse:
        """Record the request and return the fixed response."""
        self.requests_made.append(url)
        self.headers_sent.append(headers)
        self.timeouts.append(timeout)
        return FakeResponse(self.content, self.status_code)


def set_field(container: dict[str, Any], key: str, value: Any) -> None:
    """Set ``container[key]`` to ``value``, or delete the key if ``value`` is ``MISSING``."""
    if value is MISSING:
        del container[key]
    else:
        container[key] = value


def fetch(fake: FakeCensusApi) -> tuple[bytes, TableCounts]:
    """Fetch the test query's table from ``fake``."""
    return fetch_observations("UR", "ltla23", (DIMENSION,), session=fake)


# --- Fetching and checking ---------------------------------------------------


def test_fetch_returns_the_body_unchanged_with_the_table_size() -> None:
    """The bytes are exactly what the API sent, and the grid is measured."""
    fake = FakeCensusApi.serving(make_table(areas=3, categories=4))

    content, counts = fetch(fake)

    assert content == fake.content
    assert counts == TableCounts(observations=12, areas=3, categories={DIMENSION: 4})


def test_fetch_requests_the_built_url_once() -> None:
    """The whole table comes from a single request."""
    fake = FakeCensusApi.serving(make_table())

    fetch(fake)

    assert fake.requests_made == [build_observations_url("UR", "ltla23", (DIMENSION,))]


def test_fetch_sends_the_project_user_agent_and_a_timeout() -> None:
    """Requests identify the project, with no personal details, and cannot hang."""
    fake = FakeCensusApi.serving(make_table())

    fetch(fake)

    assert fake.headers_sent == [{"User-Agent": USER_AGENT}]
    assert fake.timeouts == [REQUEST_TIMEOUT_SECONDS]


def test_fetch_raises_on_http_error() -> None:
    """An error status, such as 429 for too many requests, stops the download."""
    fake = FakeCensusApi.serving(make_table(), status_code=429)

    with pytest.raises(requests.HTTPError):
        fetch(fake)


def test_fetch_rejects_a_body_that_is_not_json() -> None:
    """An HTML error page served with status 200 is not saved as data."""
    fake = FakeCensusApi(b"<html>Service unavailable</html>")

    with pytest.raises(ValueError):
        fetch(fake)


def test_fetch_rejects_json_that_is_not_an_object() -> None:
    """A JSON list or value is not a Census response."""
    fake = FakeCensusApi(b"[]")

    with pytest.raises(ValueError, match="Expected a JSON object"):
        fetch(fake)


@pytest.mark.parametrize(
    "observations",
    [MISSING, None, [], {"0": {}}],
    ids=["missing", "null", "empty", "not-a-list"],
)
def test_fetch_rejects_a_response_without_an_observations_list(observations: Any) -> None:
    """Without a non-empty list of observations there is nothing to save."""
    body = make_table()
    set_field(body, "observations", observations)

    with pytest.raises(ValueError, match="No observations list"):
        fetch(FakeCensusApi.serving(body))


@pytest.mark.parametrize("blocked_areas", [1, MISSING], ids=["one-blocked", "not-reported"])
def test_fetch_rejects_blocked_or_unreported_areas(blocked_areas: Any) -> None:
    """Blocked areas would leave holes, and an unreported count cannot be trusted."""
    body = make_table()
    set_field(body, "blocked_areas", blocked_areas)

    with pytest.raises(ValueError, match="no blocked areas"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_missing_areas() -> None:
    """Fewer areas returned than exist means the table is partial."""
    body = make_table(areas=3)
    body["total_areas"] = 4

    with pytest.raises(ValueError, match="Only 3 of 4 areas"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_fewer_observations_than_reported() -> None:
    """A truncated observation list is refused."""
    body = make_table()
    body["total_observations"] += 1

    with pytest.raises(ValueError, match="observations from"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_a_missing_cell() -> None:
    """Every area needs a count for every category."""
    body = make_table(areas=3, categories=4)
    body["observations"].pop()
    body["total_observations"] -= 1

    with pytest.raises(ValueError, match="12 combinations"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_a_missing_cell_hidden_by_a_repeated_one() -> None:
    """A duplicate cannot make up for a missing cell, even though the total matches."""
    body = make_table(areas=3, categories=4)
    body["observations"][-1] = body["observations"][0]

    with pytest.raises(ValueError, match="11 of them distinct"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_areas_that_disagree_with_the_reported_total() -> None:
    """The observations must cover as many areas as the API says it returned."""
    body = make_table(areas=3)
    body["total_areas"] = body["areas_returned"] = 4

    with pytest.raises(ValueError, match="cover 3 areas"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_observations_for_other_dimensions() -> None:
    """The response must be for the dimensions that were asked for."""
    body = make_table()
    body["observations"][0]["dimensions"][1]["dimension_id"] = "sex"

    with pytest.raises(
        ValueError, match=re.escape("An observation has dimensions ('ltla23', 'sex')")
    ):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_a_malformed_observation() -> None:
    """A changed response format fails as a bad response, not a KeyError."""
    body = make_table()
    del body["observations"][0]["dimensions"][0]["option_id"]

    with pytest.raises(ValueError, match="Unexpected observation format"):
        fetch(FakeCensusApi.serving(body))


def test_fetch_rejects_an_option_id_that_is_not_text() -> None:
    """Option IDs are strings in the API, so anything else means the format changed."""
    body = make_table()
    body["observations"][0]["dimensions"][1]["option_id"] = 4

    with pytest.raises(ValueError, match="not text"):
        fetch(FakeCensusApi.serving(body))


@pytest.mark.parametrize(
    "count",
    [None, "5", -1, 1.5, True, MISSING],
    ids=["null", "text", "negative", "fraction", "bool", "missing"],
)
def test_fetch_rejects_an_observation_without_a_valid_count(count: Any) -> None:
    """Each cell must hold a count of people: a whole number, zero or more."""
    body = make_table()
    set_field(body["observations"][0], "observation", count)

    with pytest.raises(ValueError, match="no valid count"):
        fetch(FakeCensusApi.serving(body))


# --- Saving and caching ------------------------------------------------------


def download(data_path: Path, fake: FakeCensusApi, **options: Any) -> dict[str, Any]:
    """Download the test query's table from ``fake`` to ``data_path``."""
    return download_census("UR", "ltla23", (DIMENSION,), data_path, session=fake, **options)


def test_download_saves_the_response_bytes_unchanged(tmp_path: Path) -> None:
    """The raw file is byte-for-byte what the API sent."""
    data_path = tmp_path / "census" / "table.json"
    fake = FakeCensusApi.serving(make_table())

    download(data_path, fake)

    assert data_path.read_bytes() == fake.content


def test_download_records_the_request_and_table_size_in_metadata(tmp_path: Path) -> None:
    """Metadata says where the table came from and how big it is."""
    fake = FakeCensusApi.serving(make_table(areas=3, categories=4))

    metadata = download(tmp_path / "table.json", fake, expected_categories={DIMENSION: 4})

    assert metadata["source_url"] == build_observations_url("UR", "ltla23", (DIMENSION,))
    assert metadata["row_count"] == 12
    assert metadata["details"] == {
        "source": "ONS Census 2021 API",
        "population_type": "UR",
        "area_type": "ltla23",
        "dimensions": [DIMENSION],
        "total_areas": 3,
        "categories": {DIMENSION: 4},
    }


def test_download_uses_saved_copy_without_requesting(tmp_path: Path) -> None:
    """A second run reads the saved metadata and sends no request."""
    data_path = tmp_path / "table.json"
    download(data_path, FakeCensusApi.serving(make_table()))
    second_fake = FakeCensusApi.serving(make_table())

    metadata = download(data_path, second_fake)

    assert second_fake.requests_made == []
    assert metadata == json.loads(metadata_path(data_path).read_text(encoding="utf-8"))


def test_download_refresh_downloads_again(tmp_path: Path) -> None:
    """refresh=True ignores the saved copy and replaces it."""
    data_path = tmp_path / "table.json"
    download(data_path, FakeCensusApi.serving(make_table(areas=2)))
    second_fake = FakeCensusApi.serving(make_table(areas=3))

    metadata = download(data_path, second_fake, refresh=True)

    assert len(second_fake.requests_made) == 1
    assert metadata["details"]["total_areas"] == 3


def test_download_rejects_categories_that_differ_from_the_query(tmp_path: Path) -> None:
    """A category missing from every area is caught by the expected count."""
    fake = FakeCensusApi.serving(make_table(categories=11))

    with pytest.raises(ValueError, match="Expected categories"):
        download(tmp_path / "table.json", fake, expected_categories={DIMENSION: 12})


def test_download_saves_nothing_when_the_response_is_rejected(tmp_path: Path) -> None:
    """A table that fails its checks never reaches the raw folder."""
    body = make_table()
    body["blocked_areas"] = 2

    with pytest.raises(ValueError):
        download(tmp_path / "table.json", FakeCensusApi.serving(body))

    assert list(tmp_path.iterdir()) == []


def test_rejected_refresh_keeps_the_previous_copy(tmp_path: Path) -> None:
    """A refresh that fails its checks leaves the saved file and metadata as they were."""
    data_path = tmp_path / "table.json"
    download(data_path, FakeCensusApi.serving(make_table()))
    saved = data_path.read_bytes(), metadata_path(data_path).read_bytes()
    body = make_table()
    body["blocked_areas"] = 2

    with pytest.raises(ValueError):
        download(data_path, FakeCensusApi.serving(body), refresh=True)

    assert (data_path.read_bytes(), metadata_path(data_path).read_bytes()) == saved
