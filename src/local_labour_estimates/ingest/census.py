"""Download Census 2021 tables from the ONS API and save the JSON unchanged.

A table is refused unless it is complete, so a gap is never read as a zero
later. API facts and check dates are in data-notes section 1.1.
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

# Identifier formats, checked before they go into a URL so a typo fails clearly.
_POPULATION_TYPE_PATTERN = re.compile(r"[A-Z]+(?:_[A-Z]+)*")  # "UR", "UR_HH"
_AREA_TYPE_PATTERN = re.compile(r"[a-z][a-z0-9]*")  # "ltla23", "ctry"
_DIMENSION_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")  # "sex", "resident_age_3a"


@dataclass(frozen=True)
class TableCounts:
    """Size of a downloaded Census table, recorded in its metadata.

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
    """Build the URL for one Census 2021 table covering every area of the area type.

    Dimensions keep the order given, because observations list them in that order.

    Args:
        population_type: Who is counted, for example ``"UR"``.
        area_type: Which areas, for example ``"ltla23"``.
        dimensions: Variables to cross-tabulate, for example
            ``("economic_activity_status_12a",)``.

    Returns:
        The full request URL.

    Raises:
        TypeError: If ``dimensions`` is one string, such as a one-item tuple
            missing its comma.
        ValueError: If an identifier is malformed, or dimensions are empty or
            repeated.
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

    # Commas stay unescaped: the API takes a comma-separated list.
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
            for too many requests.
        ValueError: If the response is not a JSON object, has blocked or
            missing areas, missing observations, an incomplete grid, an
            invalid count, or categories that differ from ``expected_categories``.
    """
    url = build_observations_url(population_type, area_type, dimensions)
    response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()

    # A body that is not JSON raises json.JSONDecodeError, which is a ValueError.
    body = json.loads(response.content)
    if not isinstance(body, dict):
        raise ValueError(f"Expected a JSON object from {url}, got {type(body).__name__}")
    observations = body.get("observations")
    if not isinstance(observations, list) or not observations:
        raise ValueError(f"No observations list in the response from {url}")

    # .get() so a missing field fails a check below instead of raising KeyError.
    total_areas = body.get("total_areas")
    if body.get("blocked_areas") != 0:
        # Blocked areas are withheld for disclosure control and would leave holes.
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

    Complete means one observation for every combination of the options seen,
    for example 318 areas x 12 categories.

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
    # The distinct count catches a missing cell hidden by a repeated one.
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
