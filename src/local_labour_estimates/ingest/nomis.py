"""Download datasets from the Nomis API as CSV.

Nomis (https://www.nomisweb.co.uk) publishes labour market statistics for ONS,
including the Annual Population Survey, Claimant Count and ONS model-based
unemployment estimates. All three are fetched through this one module.

Facts from the Nomis API help page (https://www.nomisweb.co.uk/api/v01/help),
checked 15 December 2026:

- CSV data is at ``/api/v01/dataset/<dataset id>.data.csv`` with query parameters.
- Each request returns at most 25,000 cells; one CSV row holds one cell.
- ``recordoffset`` (zero-based) and ``recordlimit`` page through larger results.
- Concurrent requests are limited, so requests are sent one at a time.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlencode

import requests

from local_labour_estimates import __version__
from local_labour_estimates.ingest.raw_store import metadata_path, raw_exists, save_raw

logger = logging.getLogger(__name__)

NOMIS_DATASET_URL = "https://www.nomisweb.co.uk/api/v01/dataset"

# Largest page Nomis allows for anonymous use.
MAX_ROWS_PER_REQUEST = 25_000

# Seconds to wait for a response before giving up, so a stalled request
# fails with an error instead of hanging forever.
REQUEST_TIMEOUT_SECONDS = 60

# Identifies the project without any personal details.
USER_AGENT = f"local-labour-estimates/{__version__}"

# Nomis dataset IDs look like NM_17_5: "NM", the dataset number, the version.
_DATASET_ID_PATTERN = re.compile(r"NM_\d+_\d+")

# Paging is controlled by the client, never by callers, so pages cannot overlap.
_PAGING_PARAMS = frozenset({"recordoffset", "recordlimit"})

# Account identifiers must never appear in a URL: URLs are saved in metadata
# and may be logged, so a key placed there would leak.
_SECRET_PARAMS = frozenset({"uid", "signature"})


class HttpSession(Protocol):
    """Anything with a ``requests``-style ``get`` method.

    ``requests.Session`` matches this. Tests pass a small fake instead, so they
    never call the real API.
    """

    def get(self, url: str, *, timeout: float, headers: Mapping[str, str]) -> Any:
        """Send a GET request and return a response with ``content`` and ``raise_for_status``."""
        ...


def build_data_url(
    dataset_id: str,
    params: Mapping[str, str | int],
    *,
    offset: int = 0,
    limit: int = MAX_ROWS_PER_REQUEST,
) -> str:
    """Build the URL for one page of a Nomis dataset in CSV format.

    Parameters are sorted by name, so the same request always produces the same
    URL. This keeps saved metadata comparable between runs.

    Args:
        dataset_id: Nomis dataset ID, for example ``"NM_17_5"``.
        params: Query parameters selecting the data, for example
            ``{"geography": "TYPE486", "time": "latest"}``.
        offset: Zero-based number of rows to skip, for paging.
        limit: Maximum rows to return, from 1 to 25,000.

    Returns:
        The full request URL.

    Raises:
        ValueError: If the dataset ID is malformed, the paging values are out
            of range, or ``params`` contains paging or account parameters.
    """
    if not _DATASET_ID_PATTERN.fullmatch(dataset_id):
        raise ValueError(f"Not a Nomis dataset ID: {dataset_id!r}. Expected a form like 'NM_17_5'.")
    if offset < 0:
        raise ValueError(f"offset must be zero or more, got {offset}.")
    if not 1 <= limit <= MAX_ROWS_PER_REQUEST:
        raise ValueError(f"limit must be between 1 and {MAX_ROWS_PER_REQUEST}, got {limit}.")

    # Nomis parameter names are not case-sensitive, so check them in lower case.
    names = {name.lower() for name in params}
    if names & _PAGING_PARAMS:
        raise ValueError("Do not pass recordoffset or recordlimit; use offset and limit.")
    if names & _SECRET_PARAMS:
        raise ValueError("Account identifiers (uid, signature) must not be put in URLs.")

    query = {**dict(sorted(params.items())), "recordoffset": offset, "recordlimit": limit}
    # Keep commas unescaped: Nomis uses comma-separated lists, and "20599,21001"
    # is easier to read in saved metadata than "20599%2C21001".
    return f"{NOMIS_DATASET_URL}/{dataset_id}.data.csv?{urlencode(query, safe=',')}"


def fetch_csv(
    dataset_id: str,
    params: Mapping[str, str | int],
    *,
    session: HttpSession,
    page_size: int = MAX_ROWS_PER_REQUEST,
) -> tuple[bytes, int, int]:
    """Download every page of a Nomis query and join them into one CSV.

    Pages are requested one after another, never in parallel, as Nomis limits
    concurrent requests. Each page repeats the header line; only the first copy
    is kept.

    Args:
        dataset_id: Nomis dataset ID, for example ``"NM_17_5"``.
        params: Query parameters selecting the data.
        session: Used to send the requests.
        page_size: Rows requested per page, at most 25,000.

    Returns:
        The joined CSV as bytes, the number of data rows, and the number of
        pages requested.

    Raises:
        requests.HTTPError: If Nomis returns an error status.
        ValueError: If a page is empty, its header differs from the first
            page's, or it holds more rows than were asked for.
    """
    header: bytes | None = None
    rows: list[bytes] = []
    pages = 0
    offset = 0

    while True:
        url = build_data_url(dataset_id, params, offset=offset, limit=page_size)
        response = session.get(
            url, timeout=REQUEST_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}
        )
        response.raise_for_status()
        pages += 1

        # keepends=True keeps each line's own line ending, so rows are stored
        # exactly as Nomis sent them.
        lines = response.content.splitlines(keepends=True)
        if not lines:
            raise ValueError(f"Empty response from Nomis for {url}")
        page_header, page_rows = lines[0], lines[1:]

        if header is None:
            header = page_header
        elif page_header != header:
            # Columns changing between pages would silently corrupt the join.
            raise ValueError(f"Header changed between pages at offset {offset}.")
        if len(page_rows) > page_size:
            # Paging was ignored; continuing could loop forever.
            raise ValueError(f"Nomis returned {len(page_rows)} rows for a {page_size}-row page.")

        rows.extend(page_rows)
        logger.info("%s: page %d, %d rows", dataset_id, pages, len(page_rows))

        # Stop condition: a page with fewer rows than asked for is the last one.
        # If the total is an exact multiple of page_size, the next request
        # returns only the header (0 rows), which also ends the loop.
        if len(page_rows) < page_size:
            break
        offset += page_size

    return header + b"".join(rows), len(rows), pages


def download_dataset(
    dataset_id: str,
    params: Mapping[str, str | int],
    data_path: Path,
    *,
    refresh: bool = False,
    session: HttpSession | None = None,
    page_size: int = MAX_ROWS_PER_REQUEST,
) -> dict[str, Any]:
    """Download a Nomis query to a raw CSV file, unless it is already saved.

    Args:
        dataset_id: Nomis dataset ID, for example ``"NM_17_5"``.
        params: Query parameters selecting the data.
        data_path: Where to save the CSV, for example
            ``data/raw/nomis/aps_unemployment.csv``.
        refresh: Download again even if a complete copy already exists.
        session: Used to send the requests. A new ``requests.Session`` is
            created if none is given.
        page_size: Rows requested per page, at most 25,000.

    Returns:
        The metadata for the saved file, whether newly downloaded or cached.
    """
    if raw_exists(data_path) and not refresh:
        logger.info("%s: using saved copy at %s", dataset_id, data_path)
        return json.loads(metadata_path(data_path).read_text(encoding="utf-8"))

    if session is None:
        with requests.Session() as new_session:
            content, row_count, pages = fetch_csv(
                dataset_id, params, session=new_session, page_size=page_size
            )
    else:
        content, row_count, pages = fetch_csv(
            dataset_id, params, session=session, page_size=page_size
        )

    return save_raw(
        content,
        data_path,
        # The first page's URL; later pages differ only in recordoffset.
        source_url=build_data_url(dataset_id, params, offset=0, limit=page_size),
        row_count=row_count,
        details={
            "source": "Nomis",
            "dataset_id": dataset_id,
            "params": dict(params),
            "pages": pages,
            "page_size": page_size,
        },
    )
