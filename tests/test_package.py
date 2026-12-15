"""Smoke tests for the installed package.

These check that the package can be imported and reports the right version. They
are deliberately shallow: if they fail, the install itself is broken and nothing
else in the test suite can be trusted.
"""

from importlib.metadata import version

import local_labour_estimates


def test_version_matches_installed_metadata() -> None:
    """The package version comes from pyproject.toml, not a hand-typed copy.

    ``__version__`` should equal the version recorded in the installed package
    metadata. A mismatch, or the ``"0.0.0"`` fallback, means the package is
    being imported without being installed.
    """
    # Arrange: the version the installer recorded from pyproject.toml.
    expected = version("local-labour-estimates")

    # Act: the version the package itself reports.
    actual = local_labour_estimates.__version__

    # Assert
    assert actual == expected
    assert actual != "0.0.0"
