"""Tests for the Nomis client.

None of these tests call the real API: they check the requests the client
would send, so they are fast, repeatable and put no load on Nomis.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from local_labour_estimates.ingest.http_common import USER_AGENT
from local_labour_estimates.ingest.nomis import (
    MAX_ROWS_PER_REQUEST,
    build_data_url,
    download_dataset,
    fetch_csv,
)
from local_labour_estimates.ingest.raw_store import metadata_path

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


# --- Fake Nomis server -------------------------------------------------------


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
class FakeNomis:
    """Serves a fixed table in pages, honouring recordoffset and recordlimit.

    Every requested URL and its headers are recorded, so tests can check what
    the client sent.
    """

    row_count: int
    status_code: int = 200
    requests_made: list[str] = field(default_factory=list)
    headers_sent: list[Mapping[str, str]] = field(default_factory=list)

    def get(self, url: str, *, timeout: float, headers: Mapping[str, str]) -> FakeResponse:
        """Return the page of rows that the URL asks for."""
        self.requests_made.append(url)
        self.headers_sent.append(headers)
        query = parse_qs(urlsplit(url).query)
        offset = int(query["recordoffset"][0])
        limit = int(query["recordlimit"][0])
        lines = [b"GEOGRAPHY_CODE,OBS_VALUE\r\n"]
        lines += [f"E{i:08d},{i}\r\n".encode() for i in range(self.row_count)][
            offset : offset + limit
        ]
        return FakeResponse(b"".join(lines), self.status_code)


# --- Paging -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("row_count", "expected_pages"),
    [
        (0, 1),  # empty result: one header-only page
        (3, 1),  # fits in one page
        (10, 3),  # 4 + 4 + 2
        (8, 3),  # exact multiple: 4 + 4, then a header-only page ends the loop
    ],
)
def test_fetch_csv_joins_all_pages_with_one_header(row_count: int, expected_pages: int) -> None:
    """Every row arrives exactly once, in order, under a single header."""
    fake = FakeNomis(row_count=row_count)

    content, rows, pages = fetch_csv("NM_17_5", {}, session=fake, page_size=4)

    expected = b"GEOGRAPHY_CODE,OBS_VALUE\r\n" + b"".join(
        f"E{i:08d},{i}\r\n".encode() for i in range(row_count)
    )
    assert content == expected
    assert rows == row_count
    assert pages == expected_pages


def test_fetch_csv_requests_pages_in_order() -> None:
    """Offsets advance by one page each time."""
    fake = FakeNomis(row_count=10)

    fetch_csv("NM_17_5", {}, session=fake, page_size=4)

    offsets = [parse_qs(urlsplit(url).query)["recordoffset"][0] for url in fake.requests_made]
    assert offsets == ["0", "4", "8"]


def test_fetch_csv_sends_the_project_user_agent() -> None:
    """Requests identify the project, with no personal details."""
    fake = FakeNomis(row_count=1)

    fetch_csv("NM_17_5", {}, session=fake)

    assert fake.headers_sent == [{"User-Agent": USER_AGENT}]


def test_fetch_csv_raises_on_http_error() -> None:
    """An error status stops the download instead of saving an error page."""
    fake = FakeNomis(row_count=1, status_code=500)

    with pytest.raises(requests.HTTPError):
        fetch_csv("NM_17_5", {}, session=fake)


@dataclass
class ScriptedNomis:
    """Returns pre-written page bodies in turn, to simulate a misbehaving server."""

    pages: list[bytes]

    def get(self, url: str, *, timeout: float, headers: Mapping[str, str]) -> FakeResponse:
        """Return the next scripted page, ignoring the URL."""
        return FakeResponse(self.pages.pop(0))


def test_fetch_csv_rejects_a_changed_header() -> None:
    """Pages with different columns cannot be joined safely."""
    fake = ScriptedNomis([b"A,B\n1,2\n", b"A,C\n3\n"])

    with pytest.raises(ValueError, match="Header changed"):
        fetch_csv("NM_17_5", {}, session=fake, page_size=1)


def test_fetch_csv_rejects_a_page_larger_than_requested() -> None:
    """If paging is ignored, stop rather than loop forever."""
    fake = ScriptedNomis([b"A\n1\n2\n3\n"])

    with pytest.raises(ValueError, match="rows for a 2-row page"):
        fetch_csv("NM_17_5", {}, session=fake, page_size=2)


# --- Saving and caching -----------------------------------------------------


def test_download_dataset_saves_file_and_metadata(tmp_path: Path) -> None:
    """A download writes the CSV and records the request in its metadata."""
    data_path = tmp_path / "nomis" / "aps.csv"
    fake = FakeNomis(row_count=5)

    metadata = download_dataset("NM_17_5", {"time": "latest"}, data_path, session=fake)

    assert data_path.read_bytes().count(b"\n") == 6  # header plus 5 rows
    assert metadata["row_count"] == 5
    assert metadata["source_url"] == build_data_url("NM_17_5", {"time": "latest"})
    assert metadata["details"]["dataset_id"] == "NM_17_5"
    assert metadata["details"]["params"] == {"time": "latest"}


def test_download_dataset_uses_saved_copy_without_requesting(tmp_path: Path) -> None:
    """A second run reads the saved metadata and sends no requests."""
    data_path = tmp_path / "aps.csv"
    download_dataset("NM_17_5", {}, data_path, session=FakeNomis(row_count=2))
    second_fake = FakeNomis(row_count=2)

    metadata = download_dataset("NM_17_5", {}, data_path, session=second_fake)

    assert second_fake.requests_made == []
    assert metadata == json.loads(metadata_path(data_path).read_text(encoding="utf-8"))


def test_download_dataset_refresh_downloads_again(tmp_path: Path) -> None:
    """refresh=True ignores the saved copy and replaces it."""
    data_path = tmp_path / "aps.csv"
    download_dataset("NM_17_5", {}, data_path, session=FakeNomis(row_count=2))
    second_fake = FakeNomis(row_count=3)

    metadata = download_dataset("NM_17_5", {}, data_path, refresh=True, session=second_fake)

    assert len(second_fake.requests_made) == 1
    assert metadata["row_count"] == 3
