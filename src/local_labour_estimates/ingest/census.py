"""Download Census 2021 tables from the ONS API as JSON.

Census 2021 counts for England and Wales come from the ONS API's "create a
custom dataset" endpoint, which cross-tabulates a population by area and by
one or more variables. The response is saved exactly as received; reading and
reshaping it happen later in the pipeline.

Facts from the ONS developer hub, checked 27 December 2026:

- Tables are at ``/population-types/<population type>/census-observations``,
  with an ``area-type`` and a comma-separated list of ``dimensions``. Only
  population types of type "microdata", such as ``UR``, can be used
  (https://developer.ons.gov.uk/createyourowndataset/).
- The API allows 120 requests per 10 seconds and 200 per minute. Beyond that
  it answers 429 Too Many Requests with a Retry-After header
  (https://developer.ons.gov.uk/bots/). A download here is a single request.
- ONS withholds a custom table for areas where it fails disclosure checks
  ("Protecting personal data in Census 2021 results", ONS, 2023):
  https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/methodologies/protectingpersonaldataincensus2021results

Facts from the live API, checked the same day:

- One response holds the whole table, with no paging. A query that would
  return too many rows is refused with 403, not split into pages.
- The response is a JSON object with ``observations`` and the counts
  ``total_observations``, ``total_areas``, ``areas_returned`` and
  ``blocked_areas``. ``blocked_areas`` appears to count the withheld areas.
- Each observation lists one option per dimension, the area first, followed
  by the count of people.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from local_labour_estimates.ingest.http_common import (
    REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
    HttpSession,
    session_or_new,
)
from local_labour_estimates.ingest.raw_store import raw_exists, read_metadata, save_raw

logger = logging.getLogger(__name__)

CENSUS_API_URL = "https://api.beta.ons.gov.uk/v1"

# Identifiers are checked before they go into a URL, so a typo fails here with
# a clear message rather than as an unexplained API error.
# Microdata population types are upper case, for example "UR" or "UR_HH".
_POPULATION_TYPE_PATTERN = re.compile(r"[A-Z]+(?:_[A-Z]+)*")
# Area types are lower case letters and digits, for example "ltla23" or "ctry".
_AREA_TYPE_PATTERN = re.compile(r"[a-z][a-z0-9]*")
# Dimensions are lower case words joined by single underscores, for example
# "economic_activity_status_12a".
_DIMENSION_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


@dataclass(frozen=True)
class TableCounts:
    """The size of a downloaded Census table, recorded in its metadata.

    Attributes:
        observations: Number of observations (cells) in the table.
        areas: Number of distinct areas.
        categories: Number of distinct categories of each requested
            dimension, by dimension ID.
    """

    observations: int
    areas: int
    categories: Mapping[str, int]


def build_observations_url(population_type: str, area_type: str, dimensions: Sequence[str]) -> str:
    """Build the URL for one Census 2021 table.

    Every query covers the whole area type; filtering to particular areas is
    not needed here, so it is not supported. Dimensions keep the order given,
    because each observation lists them in that order. The same arguments
    always give the same URL, which keeps saved metadata comparable.

    Args:
        population_type: Who is counted, for example ``"UR"``.
        area_type: Which areas, for example ``"ltla23"``.
        dimensions: Variables to cross-tabulate, for example
            ``("economic_activity_status_12a",)``.

    Returns:
        The full request URL.

    Raises:
        TypeError: If ``dimensions`` is a single string rather than a
            sequence of names, a slip that is easy to make with a
            one-item tuple.
        ValueError: If an identifier is malformed, no dimension is given, or
            a dimension is given twice.
    """
    if not _POPULATION_TYPE_PATTERN.fullmatch(population_type):
        raise ValueError(
            f"Not a Census population type: {population_type!r}. Expected a form like 'UR'."
        )
    if not _AREA_TYPE_PATTERN.fullmatch(area_type):
        raise ValueError(f"Not a Census area type: {area_type!r}. Expected a form like 'ltla23'.")
    if isinstance(dimensions, str):
        raise TypeError(f"dimensions must be a sequence of names, not the string {dimensions!r}.")
    if not dimensions:
        raise ValueError("Give at least one dimension.")
    for dimension in dimensions:
        if not _DIMENSION_PATTERN.fullmatch(dimension):
            raise ValueError(
                f"Not a Census dimension: {dimension!r}. "
                "Expected a form like 'economic_activity_status_12a'."
            )
    if len(set(dimensions)) != len(dimensions):
        raise ValueError(f"Each dimension can be given only once, got {list(dimensions)}.")

    # Keep commas unescaped: the API takes a comma-separated list, and it is
    # easier to read in saved metadata.
    query = urlencode({"area-type": area_type, "dimensions": ",".join(dimensions)}, safe=",")
    return f"{CENSUS_API_URL}/population-types/{population_type}/census-observations?{query}"


def fetch_observations(
    population_type: str,
    area_type: str,
    dimensions: Sequence[str],
    *,
    session: HttpSession,
    expected_categories: Mapping[str, int] | None = None,
) -> tuple[bytes, TableCounts]:
    """Download one Census 2021 table and check that it is complete.

    A table is only usable if every area has a count for every category. A
    missing cell would later be mistaken for a real zero, or would drop an
    area silently, so an incomplete response is refused rather than saved.

    Args:
        population_type: Who is counted, for example ``"UR"``.
        area_type: Which areas, for example ``"ltla23"``.
        dimensions: Variables to cross-tabulate.
        session: Used to send the request.
        expected_categories: Number of categories each dimension must have,
            by dimension ID. None skips this check.

    Returns:
        The response body exactly as received, and the size of the table.

    Raises:
        requests.HTTPError: If the API returns an error status, such as 429
            when the rate limit is exceeded.
        ValueError: If the response is not a JSON object, has no observations,
            has blocked areas, is missing areas or observations, or is not a
            complete grid of areas and categories with a valid count in each,
            or its categories differ from ``expected_categories``.
    """
    url = build_observations_url(population_type, area_type, dimensions)
    response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()

    # A body that is not JSON raises json.JSONDecodeError, a kind of
    # ValueError, so it fails like any other bad response.
    body = json.loads(response.content)
    if not isinstance(body, dict):
        raise ValueError(f"Expected a JSON object from {url}, got {type(body).__name__}")
    observations = body.get("observations")
    if not isinstance(observations, list) or not observations:
        raise ValueError(f"No observations list in the response from {url}")

    # .get() rather than [], so a missing count fails the check below with a
    # clear message instead of a KeyError.
    total_areas = body.get("total_areas")
    if body.get("blocked_areas") != 0:
        # Blocked areas are withheld for disclosure control, so the table
        # would have holes where those areas should be.
        raise ValueError(f"Expected no blocked areas, got {body.get('blocked_areas')!r} from {url}")
    if body.get("areas_returned") != total_areas:
        raise ValueError(
            f"Only {body.get('areas_returned')!r} of {total_areas!r} areas were returned from {url}"
        )
    if len(observations) != body.get("total_observations"):
        raise ValueError(
            f"Got {len(observations)} of {body.get('total_observations')!r} observations from {url}"
        )

    counts = _count_complete_grid(observations, (area_type, *dimensions))
    if expected_categories is not None and counts.categories != dict(expected_categories):
        raise ValueError(
            f"Expected categories {dict(expected_categories)}, got {counts.categories} from {url}"
        )
    if counts.areas != total_areas:
        raise ValueError(
            f"Observations cover {counts.areas} areas, but the API reports {total_areas!r} "
            f"for {url}"
        )

    logger.info(
        "Census %s by %s: %d observations, %d areas",
        population_type,
        area_type,
        counts.observations,
        counts.areas,
    )
    return response.content, counts


def _count_complete_grid(
    observations: Sequence[Any], expected_dimensions: tuple[str, ...]
) -> TableCounts:
    """Check that the observations form a complete grid, and measure it.

    Complete means exactly one observation for every combination of the
    options seen in each dimension, for example 318 areas x 12 categories.

    Args:
        observations: The ``observations`` list from the response.
        expected_dimensions: The dimension IDs each observation should list,
            area type first.

    Returns:
        The size of the table.

    Raises:
        ValueError: If an observation fails its checks, or a combination is
            missing or repeated.
    """
    keys = [_observation_key(observation, expected_dimensions) for observation in observations]

    # Distinct options in each dimension: for one variable, areas and categories.
    sizes = [len({key[position] for key in keys}) for position in range(len(expected_dimensions))]
    expected = math.prod(sizes)
    distinct = len(set(keys))
    # Checking the distinct count too catches a missing cell hidden by a repeated one.
    if len(keys) != expected or distinct != expected:
        raise ValueError(
            f"Expected one observation for each of the {expected} combinations "
            f"({' x '.join(map(str, sizes))}), got {len(keys)} observations, "
            f"{distinct} of them distinct."
        )

    return TableCounts(
        observations=len(keys),
        areas=sizes[0],
        categories=dict(zip(expected_dimensions[1:], sizes[1:], strict=True)),
    )


def _observation_key(observation: Any, expected_dimensions: tuple[str, ...]) -> tuple[str, ...]:
    """Check one observation and return its option ID in each dimension.

    Args:
        observation: One item of the response's ``observations`` list.
        expected_dimensions: The dimension IDs it should list, area type first.

    Returns:
        Its option IDs, for example ``("E06000001", "4")``.

    Raises:
        ValueError: If the observation is malformed, lists other dimensions,
            has an option ID that is not text, or has no valid count.
    """
    try:
        entries = observation["dimensions"]
        found = tuple(entry["dimension_id"] for entry in entries)
        key = tuple(entry["option_id"] for entry in entries)
        count = observation.get("observation")
    except (KeyError, TypeError) as error:
        # Report a changed format as a bad response, so the CLI prints one line.
        raise ValueError(f"Unexpected observation format: {error!r}") from error

    if found != expected_dimensions:
        raise ValueError(f"An observation has dimensions {found}, expected {expected_dimensions}.")
    if not all(isinstance(option, str) for option in key):
        raise ValueError(f"An observation has option IDs that are not text: {key!r}.")
    # bool is a subclass of int, so True would otherwise pass as a count of 1.
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError(f"Observation {key} has no valid count: {count!r}.")
    return key


def download_census(
    population_type: str,
    area_type: str,
    dimensions: Sequence[str],
    data_path: Path,
    *,
    expected_categories: Mapping[str, int] | None = None,
    refresh: bool = False,
    session: HttpSession | None = None,
) -> dict[str, Any]:
    """Download a Census table to a raw JSON file, unless it is already saved.

    Args:
        population_type: Who is counted, for example ``"UR"``.
        area_type: Which areas, for example ``"ltla23"``.
        dimensions: Variables to cross-tabulate.
        data_path: Where to save the JSON, for example
            ``data/raw/census/economic_activity_ltla23.json``.
        expected_categories: Number of categories each dimension must have,
            by dimension ID. None skips this check.
        refresh: Download again even if a complete copy already exists.
        session: Used to send the request. A new ``requests.Session`` is
            created, and closed, if none is given.

    Returns:
        The metadata for the saved file, whether newly downloaded or cached.

    Raises:
        requests.RequestException: If the request fails or the API returns
            an error status.
        ValueError: If the query is malformed or the response fails its checks.
    """
    if raw_exists(data_path) and not refresh:
        logger.info("Census: using saved copy at %s", data_path)
        return read_metadata(data_path)

    with session_or_new(session) as active_session:
        content, counts = fetch_observations(
            population_type,
            area_type,
            dimensions,
            session=active_session,
            expected_categories=expected_categories,
        )

    return save_raw(
        content,
        data_path,
        source_url=build_observations_url(population_type, area_type, dimensions),
        row_count=counts.observations,
        details={
            "source": "ONS Census 2021 API",
            "population_type": population_type,
            "area_type": area_type,
            "dimensions": list(dimensions),
            "total_areas": counts.areas,
            "categories": dict(counts.categories),
        },
    )
