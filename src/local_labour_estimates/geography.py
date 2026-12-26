"""Compare which local authorities each data source covers.

Sources rarely cover exactly the same areas: one may include Northern Ireland,
another may have no estimate for an area that did not exist in an earlier year.
These functions make every difference visible, so no area is dropped silently
when sources are joined later.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import pandas as pd


def compare_area_codes(areas_by_source: Mapping[str, Iterable[str]]) -> pd.DataFrame:
    """Show, for every area code, which sources include it.

    Args:
        areas_by_source: For each source name, the area codes it covers, for
            example ``{"aps": ["E06000005", ...], "claimant": [...]}``.
            Duplicates within a source are ignored.

    Returns:
        One row per area code, sorted, indexed by ``area_code``, with one
        True/False column per source (in the order given) and an ``in_all``
        column that is True only when every source includes the area.

    Raises:
        ValueError: If no sources are given.
    """
    if not areas_by_source:
        raise ValueError("Give at least one source to compare.")

    # Turn each source into a set once, so membership checks are fast.
    code_sets = {source: set(codes) for source, codes in areas_by_source.items()}
    all_codes = sorted(set().union(*code_sets.values()))

    table = pd.DataFrame(
        {source: [code in codes for code in all_codes] for source, codes in code_sets.items()},
        index=pd.Index(all_codes, name="area_code"),
    )
    table["in_all"] = table.all(axis=1)
    return table


def unmatched_areas(table: pd.DataFrame) -> pd.DataFrame:
    """Return only the areas that at least one source is missing.

    Args:
        table: The output of ``compare_area_codes``.

    Returns:
        The rows of ``table`` where ``in_all`` is False.
    """
    return table.loc[~table["in_all"]]
