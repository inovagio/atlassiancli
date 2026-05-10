"""Unit tests for ``application/sop_manifest.py``."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from atlassiancli.application.sop_manifest import (
    SopManifestError,
    load_manifest,
    validate_manifest,
)


def _write(tmp_path: Path, body: str) -> Path:
    """Write a minimal valid manifest under tmp_path/sop-manifest.yaml."""
    p = tmp_path / "sop-manifest.yaml"
    p.write_text(textwrap.dedent(body).lstrip())
    return p


# ---------------------------------------------------------------------------
# load_manifest
# ---------------------------------------------------------------------------


def test_load_manifest_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(SopManifestError, match="manifest not found"):
        load_manifest(tmp_path / "does-not-exist.yaml")


def test_load_manifest_rejects_top_level_sequence(tmp_path: Path) -> None:
    p = _write(tmp_path, "- foo: bar\n- baz: qux\n")
    with pytest.raises(SopManifestError, match="must be a YAML mapping"):
        load_manifest(p)


def test_load_manifest_minimal_valid(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        project:
          name: test
        rules:
          - id: r1
            sop: "01"
            description: "rule one"
            severity: blocking
            phase: story
            match:
              required_section: "Bounded Context"
            on_violation:
              message: "missing"
              fix_hint: "add it"
        """,
    )
    m = load_manifest(p)
    assert m.version == 1
    assert m.project["name"] == "test"
    assert len(m.rules) == 1
    rule = m.rules[0]
    assert rule.id == "r1"
    assert rule.sop == "01"
    assert rule.severity == "blocking"
    assert rule.phase == "story"
    assert rule.match.required_section == "Bounded Context"
    assert rule.on_violation.message == "missing"
    assert rule.on_violation.fix_hint == "add it"


def test_load_manifest_skips_rules_without_id(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "good"
            severity: blocking
            phase: story
            match:
              required_section: "X"
            on_violation:
              message: "m"
          - sop: "02"
            description: "no id; skipped"
            severity: blocking
            phase: story
            match:
              required_section: "Y"
            on_violation:
              message: "m"
        """,
    )
    m = load_manifest(p)
    assert [r.id for r in m.rules] == ["r1"]


def test_load_manifest_paths_normalised_to_tuple(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "regex rule"
            severity: blocking
            phase: commit
            match:
              regex: "abc"
              paths: ["**/*.py", "src/**"]
              exclude_paths: ["tests/**"]
            on_violation:
              message: "m"
        """,
    )
    m = load_manifest(p)
    rule = m.rules[0]
    assert rule.match.paths == ("**/*.py", "src/**")
    assert rule.match.exclude_paths == ("tests/**",)


# ---------------------------------------------------------------------------
# validate_manifest
# ---------------------------------------------------------------------------


def test_validate_manifest_clean_returns_no_errors(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "ok"
            severity: blocking
            phase: story
            match:
              required_section: "X"
            on_violation:
              message: "m"
        """,
    )
    assert validate_manifest(load_manifest(p)) == []


def test_validate_manifest_flags_unknown_severity(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "bad sev"
            severity: catastrophic
            phase: story
            match:
              required_section: "X"
            on_violation:
              message: "m"
        """,
    )
    errors = validate_manifest(load_manifest(p))
    assert any(e.field == "severity" for e in errors)


def test_validate_manifest_flags_unknown_phase(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "bad phase"
            severity: blocking
            phase: deploy
            match:
              required_section: "X"
            on_violation:
              message: "m"
        """,
    )
    errors = validate_manifest(load_manifest(p))
    assert any(e.field == "phase" for e in errors)


def test_validate_manifest_flags_no_match_clause(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "no match clause"
            severity: blocking
            phase: story
            match:
              paths: ["**"]
            on_violation:
              message: "m"
        """,
    )
    errors = validate_manifest(load_manifest(p))
    assert any(e.field == "match" for e in errors)


def test_validate_manifest_flags_invalid_regex(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: r1
            sop: "01"
            description: "bad regex"
            severity: blocking
            phase: commit
            match:
              regex: "(unterminated"
            on_violation:
              message: "m"
        """,
    )
    errors = validate_manifest(load_manifest(p))
    assert any(e.field == "match.regex" for e in errors)


def test_validate_manifest_flags_duplicate_ids(tmp_path: Path) -> None:
    p = _write(
        tmp_path,
        """
        version: 1
        rules:
          - id: dup
            sop: "01"
            description: "first"
            severity: blocking
            phase: story
            match:
              required_section: "X"
            on_violation:
              message: "m"
          - id: dup
            sop: "02"
            description: "second"
            severity: blocking
            phase: story
            match:
              required_section: "Y"
            on_violation:
              message: "m"
        """,
    )
    errors = validate_manifest(load_manifest(p))
    assert any(e.field == "id" and e.rule_id == "dup" for e in errors)


# ---------------------------------------------------------------------------
# Integration — the shipped manifest itself must validate clean.
# ---------------------------------------------------------------------------


def test_shipped_template_manifest_validates_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    shipped = repo_root / "src/atlassiancli/templates/autonomous-dev-system/sops/sop-manifest.yaml"
    assert shipped.is_file(), f"shipped manifest missing: {shipped}"
    manifest = load_manifest(shipped)
    errors = validate_manifest(manifest)
    assert errors == [], f"shipped manifest has validation errors: {errors}"
    assert len(manifest.rules) >= 20  # six SOPs, ~3-5 rules each
