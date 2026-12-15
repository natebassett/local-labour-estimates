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

import re
from collections.abc import Mapping
from urllib.parse import urlencode

NOMIS_DATASET_URL = "https://www.nomisweb.co.uk/api/v01/dataset"

# Largest page Nomis allows for anonymous use.
MAX_ROWS_PER_REQUEST = 25_000

# Nomis dataset IDs look like NM_17_5: "NM", the dataset number, the version.
_DATASET_ID_PATTERN = re.compile(r"NM_\d+_\d+")

# Paging is controlled by the client, never by callers, so pages cannot overlap.
_PAGING_PARAMS = frozenset({"recordoffset", "recordlimit"})

# Account identifiers must never appear in a URL: URLs are saved in metadata
# and may be logged, so a key placed there would leak.
_SECRET_PARAMS = frozenset({"uid", "signature"})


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
