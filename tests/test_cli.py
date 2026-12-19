"""Smoke tests for the ``lle`` command-line interface.

The tests call ``main`` with an explicit argument list instead of starting a real
process. This is faster, needs no shell, and lets pytest capture the output.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import requests

from local_labour_estimates import __version__, cli
from local_labour_estimates.cli import main
from local_labour_estimates.ingest.sources import APS_UNEMPLOYMENT


def test_version_flag_prints_version_and_exits_successfully(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``lle --version`` prints the program name and version, then exits with code 0.

    argparse's built-in version action ends the program by raising ``SystemExit``
    instead of returning, so the test must catch that exit to inspect its code.
    """
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    # readouterr() returns everything printed so far, split into stdout and stderr.
    assert capsys.readouterr().out.strip() == f"lle {__version__}"


def test_no_arguments_prints_help_and_returns_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``lle`` with no arguments shows usage help and reports success.

    Until sub-commands exist, help is the only useful thing ``lle`` can do on its
    own, so it should return 0 rather than treat this as an error.
    """
    exit_code = main([])

    assert exit_code == 0
    assert capsys.readouterr().out.startswith("usage: lle")


def test_unknown_flag_exits_with_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``lle --bogus`` is rejected with exit code 2 and names the bad flag.

    Exit code 2 is argparse's convention for a usage error. The message goes to
    stderr, so scripts reading stdout are not confused by it.
    """
    with pytest.raises(SystemExit) as exit_info:
        main(["--bogus"])

    assert exit_info.value.code == 2
    assert "--bogus" in capsys.readouterr().err


# --- lle download ------------------------------------------------------------


class FakeDownloader:
    """Stands in for ``download_dataset``, recording how it was called."""

    def __init__(self, error: Exception | None = None) -> None:
        """Optionally fail with ``error`` instead of returning metadata."""
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self,
        dataset_id: str,
        params: Mapping[str, str | int],
        data_path: Path,
        *,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """Record the call and return metadata like the real function."""
        self.calls.append(
            {"dataset_id": dataset_id, "params": params, "data_path": data_path, "refresh": refresh}
        )
        if self.error is not None:
            raise self.error
        return {"row_count": 5600, "retrieved_at": "2026-12-19T10:00:00+00:00"}


@pytest.fixture
def fake_downloader(monkeypatch: pytest.MonkeyPatch) -> FakeDownloader:
    """Replace the real downloader inside the CLI for one test, so no request is sent."""
    fake = FakeDownloader()
    # monkeypatch undoes this replacement automatically when the test ends.
    monkeypatch.setattr(cli, "download_dataset", fake)
    return fake


def test_download_aps_uses_the_registered_query(
    fake_downloader: FakeDownloader, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``lle download aps`` downloads the APS query into the chosen data folder."""
    exit_code = main(["download", "aps", "--data-dir", str(tmp_path)])

    assert exit_code == 0
    assert fake_downloader.calls == [
        {
            "dataset_id": APS_UNEMPLOYMENT.dataset_id,
            "params": APS_UNEMPLOYMENT.params,
            "data_path": APS_UNEMPLOYMENT.path(tmp_path),
            "refresh": False,
        }
    ]
    assert capsys.readouterr().out.startswith("aps: 5600 rows in ")


def test_download_refresh_flag_is_passed_on(fake_downloader: FakeDownloader) -> None:
    """``--refresh`` asks the downloader to ignore a saved copy."""
    main(["download", "aps", "--refresh"])

    assert fake_downloader.calls[0]["refresh"] is True


def test_download_unknown_source_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    """A source that is not registered is rejected before anything is downloaded."""
    with pytest.raises(SystemExit) as exit_info:
        main(["download", "not-a-source"])

    assert exit_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_download_failure_reports_error_and_returns_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A network failure gives a one-line message and exit code 1, not a traceback."""
    monkeypatch.setattr(
        cli, "download_dataset", FakeDownloader(error=requests.ConnectionError("no network"))
    )

    exit_code = main(["download", "aps"])

    assert exit_code == 1
    assert "lle: downloading aps failed: no network" in capsys.readouterr().err
