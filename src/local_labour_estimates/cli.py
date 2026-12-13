"""Command-line interface for the project.

The ``lle`` command is the single entry point to every pipeline step. For now it
only reports the installed version; sub-commands (for example ``lle ingest aps``)
are added as each step is built.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from local_labour_estimates import __version__


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the ``lle`` command.

    Kept separate from ``main`` so tests can inspect the parser without running
    anything, and so sub-commands can be registered in one place later.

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
    parser.parse_args(argv)
    # No sub-commands exist yet, so running ``lle`` on its own shows usage help.
    parser.print_help()
    return 0


if __name__ == "__main__":
    # Allows ``python -m local_labour_estimates.cli`` as well as the ``lle`` command.
    raise SystemExit(main())
