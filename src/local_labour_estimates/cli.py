"""Command-line interface for the project.

The ``lle`` command is the single entry point to every pipeline step. Each step
is a sub-command, for example ``lle download aps``; more are added as each step
is built.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import requests

from local_labour_estimates import __version__
from local_labour_estimates.ingest.census import download_census
from local_labour_estimates.ingest.nomis import download_dataset
from local_labour_estimates.ingest.sources import CENSUS_QUERIES, NOMIS_QUERIES, RAW_DATA_DIR


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the ``lle`` command.

    Kept separate from ``main`` so tests can inspect the parser without running
    anything, and so sub-commands are registered in one place.

    Returns:
        A configured ``argparse.ArgumentParser``.
    """
    parser = argparse.ArgumentParser(
        prog="lle",
        description="Local labour estimates: data pipeline and small-area models.",
    )
    # The built-in "version" action prints the string and exits with code 0.
    # %(prog)s is replaced by the program name ("lle").
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    # dest="command" stores the chosen sub-command's name, or None if none was given.
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    download = commands.add_parser(
        "download",
        help="download a source's raw data",
        description="Download a source's raw data, unless a complete copy is already saved.",
    )
    download.add_argument(
        "source",
        # Choices come from the query registries, so a new source appears here
        # automatically and a misspelt one is rejected with a usage error.
        choices=sorted([*NOMIS_QUERIES, *CENSUS_QUERIES]),
        help="which source to download",
    )
    download.add_argument(
        "--refresh",
        action="store_true",
        help="download again even if a saved copy exists",
    )
    download.add_argument(
        "--data-dir",
        type=Path,
        default=RAW_DATA_DIR,
        help=f"root folder for raw data (default: {RAW_DATA_DIR})",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Arguments to parse. ``None`` means use the real command line
            (``sys.argv``); tests pass an explicit list instead.

    Returns:
        Process exit code, where 0 means success.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        # No sub-command given: show what the tool can do.
        parser.print_help()
        return 0

    # Progress messages from the pipeline go to stderr, keeping stdout for results.
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.command == "download":
        return _download(args.source, data_dir=args.data_dir, refresh=args.refresh)

    # Unreachable while every sub-command is handled above; kept as a safeguard.
    parser.error(f"unknown command {args.command!r}")


def _download(source: str, *, data_dir: Path, refresh: bool) -> int:
    """Download one registered source and report where it was saved.

    Args:
        source: Name of a query in ``NOMIS_QUERIES`` or ``CENSUS_QUERIES``.
        data_dir: Root folder for raw data.
        refresh: Download again even if a saved copy exists.

    Returns:
        0 on success, 1 if the download failed.
    """
    try:
        # Each registry has its own client. argparse has already checked that
        # the name is registered, and no name is in both registries.
        if source in CENSUS_QUERIES:
            census_query = CENSUS_QUERIES[source]
            path = census_query.path(data_dir)
            metadata = download_census(
                census_query.population_type,
                census_query.area_type,
                census_query.dimensions,
                path,
                expected_categories=census_query.expected_categories,
                refresh=refresh,
            )
        else:
            nomis_query = NOMIS_QUERIES[source]
            path = nomis_query.path(data_dir)
            metadata = download_dataset(
                nomis_query.dataset_id, nomis_query.params, path, refresh=refresh
            )
    except (requests.RequestException, ValueError) as error:
        # Expected failures (network problems, bad responses) get a one-line
        # message instead of a traceback; anything else is a bug and should show one.
        print(f"lle: downloading {source} failed: {error}", file=sys.stderr)
        return 1

    print(
        f"{source}: {metadata['row_count']} rows in {path} (retrieved {metadata['retrieved_at']})"
    )
    return 0


if __name__ == "__main__":
    # Allows ``python -m local_labour_estimates.cli`` as well as the ``lle`` command.
    raise SystemExit(main())
