"""Unit tests for ``application/install_agent.py``."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from atlassiancli.application.install_agent import (
    InstallAgentError,
    InstallAgentOptions,
    install_agent_kit,
)

# Files that must land in the user's repo after a clean install. Spread
# spans dotfiles, nested directories, suffix-stripped templates, and the
# ``.example`` rename — covers every code path in ``_retarget``.
_REQUIRED_FILES = (
    ".editorconfig",
    ".pre-commit-config.yaml",
    ".github/copilot-instructions.md",
    ".github/prompts/devcycle.prompt.md",
    ".github/prompts/thinking-beast-mode.prompt.md",
    ".vscode/devcycle-config.json",
    ".vscode/mcp.json",
    ".vscode/settings.json",
    "docs/architecture/ARCHITECTURE.md",
    "docs/architecture/SECURITY.md",
    "docs/architecture/ai_safety.md",
    "docs/architecture/data_handling.md",
    "docs/architecture/story_authoring.md",
    "scripts/sop-commit-gate.sh",
    "scripts/sop-story-check.sh",
    "sonar-project.properties",
    "sops/01-architecture.sop.md",
    "sops/02-security.sop.md",
    "sops/03-code-quality.sop.md",
    "sops/04-testing.sop.md",
    "sops/05-logging.sop.md",
    "sops/06-monitoring.sop.md",
    "sops/sop-manifest.yaml",
)


# Files that must NEVER end up in the user's repo. INSTALL.md and README.md
# at the kit root document the kit itself, not project content.
_FORBIDDEN_FILES = (
    "INSTALL.md",
    "README.md",
)


class InstallAgentHappyPathTests(unittest.TestCase):
    def test_creates_full_kit(self) -> None:
        with TemporaryDirectory() as td:
            opts = InstallAgentOptions(repo_root=Path(td))
            result = install_agent_kit(opts)

            for required in _REQUIRED_FILES:
                self.assertTrue(
                    (Path(td) / required).is_file(),
                    f"missing after install: {required}",
                )
            for forbidden in _FORBIDDEN_FILES:
                self.assertFalse(
                    (Path(td) / forbidden).is_file(),
                    f"unexpected kit doc landed in repo: {forbidden}",
                )

            self.assertEqual(result.skipped_count, 0)
            self.assertGreater(result.created_count, 15)
            self.assertFalse(result.dry_run)
            self.assertTrue(result.next_steps)

    def test_strips_template_suffix_on_output(self) -> None:
        # ``foo.md.template`` in the kit must land as ``foo.md`` in the
        # repo. Source files keep the ``.template`` suffix; output files
        # never should.
        with TemporaryDirectory() as td:
            install_agent_kit(InstallAgentOptions(repo_root=Path(td)))
            self.assertTrue((Path(td) / "sops/01-architecture.sop.md").is_file())
            self.assertFalse((Path(td) / "sops/01-architecture.sop.md.template").is_file())

    def test_renames_sonar_properties_example(self) -> None:
        # ``sonar-project.properties.example`` is a kit-side filename so
        # contributors don't trip pre-commit on the placeholder values; the
        # install must drop ``.example`` so the gate config finds it.
        with TemporaryDirectory() as td:
            install_agent_kit(InstallAgentOptions(repo_root=Path(td)))
            self.assertTrue((Path(td) / "sonar-project.properties").is_file())
            self.assertFalse((Path(td) / "sonar-project.properties.example").is_file())

    def test_marks_gate_scripts_executable(self) -> None:
        # importlib.resources extracts package data as 0o644. The SOP gate
        # scripts MUST be executable or pre-commit / CI invocations fail
        # with "permission denied".
        with TemporaryDirectory() as td:
            install_agent_kit(InstallAgentOptions(repo_root=Path(td)))
            for script in ("scripts/sop-commit-gate.sh", "scripts/sop-story-check.sh"):
                p = Path(td) / script
                self.assertTrue(os.access(p, os.X_OK), f"not executable: {script}")


class InstallAgentIdempotencyTests(unittest.TestCase):
    def test_second_run_skips_all_files(self) -> None:
        with TemporaryDirectory() as td:
            install_agent_kit(InstallAgentOptions(repo_root=Path(td)))
            second = install_agent_kit(InstallAgentOptions(repo_root=Path(td)))
            self.assertGreater(second.skipped_count, 15)
            self.assertEqual(second.created_count, 0)

    def test_force_overwrites(self) -> None:
        # Install once, edit a file, install again with force — the edit
        # must be replaced by the original kit content.
        with TemporaryDirectory() as td:
            install_agent_kit(InstallAgentOptions(repo_root=Path(td)))
            target = Path(td) / "sops/sop-manifest.yaml"
            self.assertTrue(target.is_file())
            target.write_text("LOCAL EDIT", encoding="utf-8")
            install_agent_kit(InstallAgentOptions(repo_root=Path(td), force=True))
            self.assertNotEqual(target.read_text(encoding="utf-8"), "LOCAL EDIT")

    def test_dry_run_writes_nothing(self) -> None:
        with TemporaryDirectory() as td:
            result = install_agent_kit(InstallAgentOptions(repo_root=Path(td), dry_run=True))
            self.assertTrue(result.dry_run)
            self.assertGreater(len(result.file_outcomes), 0)
            for outcome in result.file_outcomes:
                self.assertIn(outcome.action, ("would_create", "would_overwrite"))
            for required in _REQUIRED_FILES:
                self.assertFalse((Path(td) / required).exists())


class InstallAgentErrorTests(unittest.TestCase):
    def test_rejects_missing_repo_root(self) -> None:
        with TemporaryDirectory() as td:
            missing = Path(td) / "does-not-exist"
            with self.assertRaises(InstallAgentError):
                install_agent_kit(InstallAgentOptions(repo_root=missing))


if __name__ == "__main__":
    unittest.main()
