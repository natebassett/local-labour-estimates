"""Tests for the Nomis client.

None of these tests call the real API: they check the requests the client
would send, so they are fast, repeatable and put no load on Nomis.
"""

import pytest

from local_labour_estimates.ingest.nomis import MAX_ROWS_PER_REQUEST, build_data_url

BASE = "https://www.nomisweb.co.uk/api/v01/dataset"


def test_url_has_csv_path_sorted_params_and_paging() -> None:
    """Parameters appear in name order, followed by the paging values."""
    url = build_data_url("NM_17_5", {"variable": 83, "geography": "TYPE486"}, offset=0, limit=100)

    assert url == (
        f"{BASE}/NM_17_5.data.csv?geography=TYPE486&variable=83&recordoffset=0&recordlimit=100"
    )


def test_same_params_in_any_order_give_the_same_url() -> None:
    """The URL does not depend on the order the parameters were written in."""
    first = build_data_url("NM_17_5", {"a": 1, "b": 2})
    second = build_data_url("NM_17_5", {"b": 2, "a": 1})

    assert first == second


def test_commas_in_lists_are_kept_readable() -> None:
    """Comma-separated lists are not percent-encoded."""
    url = build_data_url("NM_17_5", {"measures": "20100,20701"})

    assert "measures=20100,20701" in url


def test_default_page_is_the_largest_nomis_allows() -> None:
    """Without paging arguments, the first page of the maximum size is requested."""
    url = build_data_url("NM_17_5", {})

    assert url.endswith(f"recordoffset=0&recordlimit={MAX_ROWS_PER_REQUEST}")


@pytest.mark.parametrize("dataset_id", ["NM_17", "nm_17_5", "NM_17_5; DROP", ""])
def test_malformed_dataset_id_is_rejected(dataset_id: str) -> None:
    """Anything not shaped like NM_<number>_<number> is refused."""
    with pytest.raises(ValueError, match="Not a Nomis dataset ID"):
        build_data_url(dataset_id, {})


@pytest.mark.parametrize(
    ("offset", "limit"),
    [(-1, 100), (0, 0), (0, MAX_ROWS_PER_REQUEST + 1)],
)
def test_out_of_range_paging_is_rejected(offset: int, limit: int) -> None:
    """Negative offsets, empty pages and pages above the Nomis limit are refused."""
    with pytest.raises(ValueError):
        build_data_url("NM_17_5", {}, offset=offset, limit=limit)


@pytest.mark.parametrize("name", ["recordoffset", "RecordLimit"])
def test_paging_params_cannot_be_passed_directly(name: str) -> None:
    """Paging belongs to the client, whatever the capitalisation."""
    with pytest.raises(ValueError, match="recordoffset or recordlimit"):
        build_data_url("NM_17_5", {name: 10})


@pytest.mark.parametrize("name", ["uid", "Signature"])
def test_account_identifiers_are_refused(name: str) -> None:
    """Keys never go into URLs, because URLs are saved and logged."""
    with pytest.raises(ValueError, match="must not be put in URLs"):
        build_data_url("NM_17_5", {name: "0x123"})
