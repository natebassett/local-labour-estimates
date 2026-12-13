"""Local labour estimates: small-area estimation of local authority unemployment.

This package combines published survey estimates (Annual Population Survey),
administrative data (Claimant Count) and Census 2021 characteristics to estimate
unemployment for each local authority, with honest measures of uncertainty.

Sub-modules are added as the project grows (data ingest, pipeline, models).
"""

from importlib.metadata import PackageNotFoundError, version

try:
    # Read the version from the installed package's metadata. The version is then
    # defined in one place (pyproject.toml) and never copied by hand.
    __version__ = version("local-labour-estimates")
except PackageNotFoundError:  # pragma: no cover - only when running uninstalled source
    # Fallback so the package can still be imported straight from a source checkout.
    __version__ = "0.0.0"

# Names that form the package's public interface.
__all__ = ["__version__"]
