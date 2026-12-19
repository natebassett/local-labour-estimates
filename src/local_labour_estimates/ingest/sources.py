"""The exact queries used to download each source.

Each source is described as data (a ``NomisQuery``) rather than as code, so
adding a source means adding one definition here. Every choice in a query is a
methodological decision, so each one is explained beside it, with the date it
was checked against the live API.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

# Default location of raw downloads, relative to the project root. The folder
# is git-ignored, so raw data is never committed.
RAW_DATA_DIR = Path("data/raw")


@dataclass(frozen=True)
class NomisQuery:
    """One Nomis download: which dataset, which slice of it, and where it is saved.

    Attributes:
        name: Short identifier used on the command line, for example ``"aps"``.
        dataset_id: Nomis dataset ID, for example ``"NM_17_5"``.
        params: Query parameters selecting the slice of the dataset.
        filename: Name of the raw CSV file inside ``<data dir>/nomis/``.
        description: One line saying what the file contains.
    """

    name: str
    dataset_id: str
    params: Mapping[str, str | int]
    filename: str
    description: str

    def path(self, data_dir: Path = RAW_DATA_DIR) -> Path:
        """Return where this query's raw CSV is saved.

        Args:
            data_dir: Root folder for raw data.

        Returns:
            The file path, for example ``data/raw/nomis/aps_unemployment_rate.csv``.
        """
        return data_dir / "nomis" / self.filename


# Annual Population Survey: ILO unemployment rate, aged 16 and over.
# Checked against the live API on 19 December 2026.
APS_UNEMPLOYMENT = NomisQuery(
    name="aps",
    dataset_id="NM_17_5",
    # MappingProxyType is a read-only view, so the shared query cannot be
    # changed by accident while the program runs.
    params=MappingProxyType(
        {
            # Local authorities, district / unitary, on April 2023 boundaries:
            # 350 areas in England, Wales and Scotland. Claimant Count and the
            # ONS model-based estimates use the same boundaries, so the three
            # sources line up without re-mapping.
            "geography": "TYPE424",
            # Variable 83: "Unemployment rate - aged 16+".
            "variable": 83,
            # Three 12-month periods around Census day (21 March 2021), so the
            # pairing with the Census can be chosen later, plus the latest
            # period. Codes are explicit, not "latest", so the same request
            # always returns the same periods. Uses "date", not "time": "time"
            # reads a pair of values as a range of every period between them.
            "date": "2021-03,2021-06,2021-09,2026-06",
            # No "measures" filter: all four measures (rate, numerator,
            # denominator, confidence) are kept. Asking for the rate alone
            # blanks the rate for areas whose confidence interval is
            # unreliable, which is about half of them.
        }
    ),
    filename="aps_unemployment_rate.csv",
    description="APS unemployment rate 16+, all local authorities (April 2023), four periods.",
)

# Every Nomis query, by name, for the command line.
NOMIS_QUERIES: Mapping[str, NomisQuery] = MappingProxyType(
    {APS_UNEMPLOYMENT.name: APS_UNEMPLOYMENT}
)
