"""Tests for comparing area coverage across sources."""

import pytest

from local_labour_estimates.geography import compare_area_codes, unmatched_areas


def test_every_code_from_any_source_appears_once_in_order() -> None:
    """The table covers the union of all codes, sorted, without duplicates."""
    table = compare_area_codes({"a": ["E2", "E1", "E1"], "b": ["E3"]})

    assert list(table.index) == ["E1", "E2", "E3"]
    assert table.index.name == "area_code"


def test_columns_show_membership_per_source_and_in_all() -> None:
    """Each source column says whether it has the area; in_all needs every source."""
    table = compare_area_codes({"aps": ["E1", "E2"], "claimant": ["E1", "E2", "N1"]})

    assert list(table.columns) == ["aps", "claimant", "in_all"]
    assert table.loc["E1"].tolist() == [True, True, True]
    assert table.loc["N1"].tolist() == [False, True, False]


def test_unmatched_areas_lists_only_areas_some_source_lacks() -> None:
    """Areas present everywhere are left out; every gap is kept."""
    table = compare_area_codes({"aps": ["E1", "E2"], "claimant": ["E1", "N1"]})

    assert list(unmatched_areas(table).index) == ["E2", "N1"]


def test_identical_sources_have_no_unmatched_areas() -> None:
    """Two sources with the same areas match completely."""
    table = compare_area_codes({"aps": ["E1", "E2"], "model": ["E2", "E1"]})

    assert unmatched_areas(table).empty


def test_no_sources_is_an_error() -> None:
    """An empty comparison is a mistake, not an empty result."""
    with pytest.raises(ValueError, match="at least one source"):
        compare_area_codes({})
