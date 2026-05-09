"""CLI entry point.

PR 1 ships only the argparse skeleton + `--version`. Subcommands land in PR 3
(Atlassian basics), PR 4 (story analysis), and PR 5 (doc framework bridge).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from atlassiancli import __version__

PROG_NAME = "atlassiancli"


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser.

    Subcommand registration is deferred until later PRs; for now the parser
    only knows about ``--version`` and the implicit ``--help``.
    """
    parser = argparse.ArgumentParser(
        prog=PROG_NAME,
        description=(
            "Standalone, zero-pip-dep CLI for Atlassian (Jira + Confluence) operations. "
            "Designed for both human use and agent-driven autonomous-development workflows."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{PROG_NAME} {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI.

    Returns the process exit code. ``--version`` and ``--help`` are handled by
    argparse (which calls ``sys.exit`` directly via ``SystemExit``); when
    invoked with no arguments we print help to stdout and exit 0.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    # No subcommands registered yet — print help and exit cleanly. Once PR 3
    # adds subparsers this branch will dispatch to the chosen handler.
    del args  # unused until subcommands land
    parser.print_help(sys.stdout)
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised via __main__.py
    raise SystemExit(main())
