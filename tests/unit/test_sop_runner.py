"""Unit tests for ``application/sop_runner.py``."""

from __future__ import annotations

import textwrap
import subprocess
from pathlib import Path

import pytest

from atlassiancli.application.sop_manifest import load_manifest
from atlassiancli.application.sop_runner import (
    run_commit_gate,
    run_story_check,
    staged_files_from_git,
)


def _write(tmp_path: Path, body: str, name: str = "sop-manifest.yaml") -> Path:
    p = tmp_path / name
    p.write_text(textwrap.dedent(body).lstrip())
    return p


# ---------------------------------------------------------------------------
# run_story_check — required_section behaviour
# ---------------------------------------------------------------------------


@pytest.fixture
def story_manifest(tmp_path: Path):
    return load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: arch.story.bounded_context
                sop: "01"
                description: "needs bounded context"
                severity: blocking
                phase: story
                match:
                  required_section: "Bounded Context"
                on_violation:
                  message: "missing bounded context"
              - id: arch.story.layer
                sop: "01"
                description: "needs layer"
                severity: blocking
                phase: story
                match:
                  required_section: "Layer"
                on_violation:
                  message: "missing layer"
            """,
        )
    )


def test_story_check_passes_when_all_sections_present(story_manifest) -> None:
    desc = "## Bounded Context\nctx-foo\n## Layer\n3\n"
    assert run_story_check(story_manifest, description=desc) == []


def test_story_check_flags_each_missing_section(story_manifest) -> None:
    desc = "## Bounded Context\nctx-foo\n# (no layer section)\n"
    findings = run_story_check(story_manifest, description=desc)
    assert [f.rule_id for f in findings] == ["arch.story.layer"]


def test_story_check_treats_headings_case_insensitively(story_manifest) -> None:
    desc = "### bounded context\n## LAYER\n"
    assert run_story_check(story_manifest, description=desc) == []


def test_story_check_accepts_section_with_trailing_subtitle(story_manifest) -> None:
    desc = "## Bounded Context — Mnemos\n## Layer: Foundation\n"
    assert run_story_check(story_manifest, description=desc) == []


def test_story_check_skips_commit_only_rules(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: x
                sop: "01"
                description: "commit-only"
                severity: blocking
                phase: commit
                match:
                  regex: "secret"
                on_violation:
                  message: "no secrets"
            """,
        )
    )
    # Story-time evaluation should ignore commit-phase rules.
    assert run_story_check(manifest, description="anything") == []


# ---------------------------------------------------------------------------
# run_commit_gate — regex paths + excludes
# ---------------------------------------------------------------------------


def test_commit_gate_regex_matches_in_path(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: secret_check
                sop: "02"
                description: "no GitHub PATs"
                severity: blocking
                phase: commit
                match:
                  regex: "ghp_[A-Za-z0-9]{30,}"
                  paths: ["**/*.py"]
                on_violation:
                  message: "secret detected"
                  fix_hint: "rotate it"
            """,
        )
    )
    leak = tmp_path / "leak.py"
    leak.write_text("token = 'ghp_aBcDefGhIjKlMnOpQrStUvWxYz1234567890'\n")
    findings = run_commit_gate(
        manifest, staged_files=["leak.py"], repo_root=tmp_path
    )
    assert len(findings) == 1
    assert findings[0].rule_id == "secret_check"
    assert findings[0].where == "leak.py"


def test_commit_gate_skips_when_path_excluded(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: r
                sop: "02"
                description: "..."
                severity: blocking
                phase: commit
                match:
                  regex: "ghp_[A-Za-z0-9]{30,}"
                  paths: ["**/*.py"]
                  exclude_paths: ["tests/**"]
                on_violation:
                  message: "x"
            """,
        )
    )
    (tmp_path / "tests").mkdir()
    leak = tmp_path / "tests" / "leak.py"
    leak.write_text("token = 'ghp_aBcDefGhIjKlMnOpQrStUvWxYz1234567890'\n")
    assert run_commit_gate(
        manifest, staged_files=["tests/leak.py"], repo_root=tmp_path
    ) == []


def test_commit_gate_handles_recursive_glob_at_root(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: r
                sop: "02"
                description: "..."
                severity: blocking
                phase: commit
                match:
                  regex: "ghp_[A-Za-z0-9]{30,}"
                  paths: ["**/*"]
                on_violation:
                  message: "x"
            """,
        )
    )
    leak = tmp_path / "config.py"
    leak.write_text("token = 'ghp_aBcDefGhIjKlMnOpQrStUvWxYz1234567890'\n")
    findings = run_commit_gate(
        manifest, staged_files=["config.py"], repo_root=tmp_path
    )
    assert len(findings) == 1


def test_commit_gate_passes_on_clean_diff(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: r
                sop: "02"
                description: "..."
                severity: blocking
                phase: commit
                match:
                  regex: "ghp_[A-Za-z0-9]{30,}"
                  paths: ["**/*.py"]
                on_violation:
                  message: "x"
            """,
        )
    )
    clean = tmp_path / "clean.py"
    clean.write_text("import os\nx = os.environ['TOKEN']\n")
    assert run_commit_gate(
        manifest, staged_files=["clean.py"], repo_root=tmp_path
    ) == []


def test_commit_gate_shell_rule_zero_exit_passes(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: r
                sop: "01"
                description: "shell"
                severity: blocking
                phase: commit
                match:
                  shell: "true"
                on_violation:
                  message: "x"
            """,
        )
    )
    assert run_commit_gate(manifest, staged_files=[], repo_root=tmp_path) == []


def test_commit_gate_shell_rule_nonzero_exit_triggers(tmp_path: Path) -> None:
    manifest = load_manifest(
        _write(
            tmp_path,
            """
            version: 1
            rules:
              - id: r
                sop: "01"
                description: "shell"
                severity: blocking
                phase: commit
                match:
                  shell: "false"
                on_violation:
                  message: "shell rule fired"
            """,
        )
    )
    findings = run_commit_gate(manifest, staged_files=[], repo_root=tmp_path)
    assert len(findings) == 1
    assert findings[0].rule_id == "r"


def test_staged_files_from_git_outside_repo_returns_empty(tmp_path: Path) -> None:
    # No git init in tmp_path → command exits non-zero → empty list.
    assert staged_files_from_git(tmp_path) == []
