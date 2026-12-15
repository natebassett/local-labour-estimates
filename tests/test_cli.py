"""Smoke tests for the ``lle`` command-line interface.

The tests call ``main`` with an explicit argument list instead of starting a real
process. This is faster, needs no shell, and lets pytest capture the output.
"""

import pytest

from local_labour_estimates import __version__
from local_labour_estimates.cli import main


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
