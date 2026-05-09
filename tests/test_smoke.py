"""Smoke tests for PR 1: the package imports, exposes a version, and the CLI runs."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch


class VersionAttributeTests(unittest.TestCase):
    """The package exposes ``__version__`` and it tracks the installed
    distribution metadata. We do not pin to a specific string here — that
    just creates drift every release. The contract is "matches what
    ``pip show inovagio-atlassian`` reports", which is what the package
    metadata says."""

    def test_version_is_exposed(self) -> None:
        from importlib.metadata import version as pkg_version

        from atlassiancli import __version__

        self.assertEqual(__version__, pkg_version("inovagio-atlassian"))

    def test_version_is_string(self) -> None:
        from atlassiancli import __version__

        self.assertIsInstance(__version__, str)


class CliMainImportTests(unittest.TestCase):
    """The CLI entry point is importable as a module-level callable."""

    def test_main_callable_is_importable(self) -> None:
        from atlassiancli.cli.main import main

        self.assertTrue(callable(main))


class CliVersionFlagTests(unittest.TestCase):
    """Running the CLI with ``--version`` prints ``atlassiancli <version>`` and exits 0."""

    def test_version_flag_prints_expected_string(self) -> None:
        from importlib.metadata import version as pkg_version

        from atlassiancli.cli.main import main

        buffer = io.StringIO()
        # argparse's `action="version"` prints to stdout (Python 3.4+) then
        # raises SystemExit(0). Capture stdout and assert on its content.
        with (
            patch.object(sys, "argv", ["atlassiancli", "--version"]),
            redirect_stdout(buffer),
            self.assertRaises(SystemExit) as ctx,
        ):
            main()
        self.assertEqual(ctx.exception.code, 0)

        output = buffer.getvalue().strip()
        self.assertIn(f"atlassiancli {pkg_version('inovagio-atlassian')}", output)


class CliNoArgsTests(unittest.TestCase):
    """Running the CLI with no arguments prints help and exits non-zero.

    PR 3 swapped the PR 1 stub for the full atlassian_v3 dispatcher, which
    by design returns 1 when the user provides no subcommand (so shell
    pipelines surface "you forgot a command"). The smoke assertion is now
    "exit code is non-zero AND help text was printed", which is the
    behaviour we genuinely want — the original PR 1 stub returned 0
    because it had nothing to dispatch to.
    """

    def test_no_args_prints_help_and_returns_nonzero(self) -> None:
        from atlassiancli.cli.main import main

        buffer = io.StringIO()
        with patch.object(sys, "argv", ["atlassiancli"]), redirect_stdout(buffer):
            exit_code = main()

        self.assertNotEqual(exit_code, 0)
        output = buffer.getvalue()
        # `argparse` help always begins with "usage:" and lists the program name.
        self.assertIn("usage:", output)
        self.assertIn("atlassiancli", output)


if __name__ == "__main__":
    unittest.main()
