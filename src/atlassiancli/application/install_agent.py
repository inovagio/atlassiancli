"""``framework install-agent`` — deploy the autonomous-dev-system kit.

Copies the kit shipped inside the package at
``atlassiancli/templates/autonomous-dev-system/`` into the user's repo so
they can light up the autonomous-dev workflow (DevCycle agent, prompts,
SOPs, gate scripts, MCP config, pre-commit hooks).

Pairs with :func:`framework_bootstrap.scaffold_product`: bootstrap writes
the *per-product* doc tree under ``docs/<product>/``; install-agent
writes the *project-wide* kit at the repo root (``.github/``,
``.vscode/``, ``sops/``, ``scripts/``, ``docs/architecture/``, root
configs).

Design principles mirror :mod:`framework_bootstrap`:

- **Idempotent.** Existing files skipped; ``--force`` to overwrite.
- **No network.** Pure file-copy operation.
- **No template substitution.** Kit files are landed verbatim. Operators
  customise placeholders (``<PROJECT_NAME>`` etc.) themselves per the
  README's table — there are too many context-specific choices to bake
  into a generic install command.
- **Suffix stripping.** ``.template`` is stripped on output, so SOPs and
  arch docs land at canonical paths. ``sonar-project.properties.example``
  loses ``.example`` because the gate config expects the real filename.
- **Executable bit.** ``scripts/sop-*.sh`` get ``0o755`` after copy;
  importlib.resources extracts as 0o644 by default.
"""

from __future__ import annotations

import stat
from dataclasses import dataclass, field
from pathlib import Path

# Files at the kit root that document the kit itself, not part of the
# install. INSTALL.md is the install recipe; README.md is the kit's
# README. Neither belongs in a user's repo at the install path.
_KIT_ROOT_DOC_FILES = frozenset({"INSTALL.md", "README.md"})

# Filenames that need an executable bit after copy. Listed by basename
# because they all live under ``scripts/`` and the kit doesn't currently
# ship any other executables.
_EXECUTABLE_BASENAMES = frozenset({"sop-commit-gate.sh", "sop-story-check.sh"})


@dataclass(frozen=True)
class InstallAgentOptions:
    repo_root: Path = Path(".")
    """Where the kit will be written (the user's project root)."""

    force: bool = False
    """When True, overwrite existing files. When False, skip."""

    dry_run: bool = False
    """When True, report what would be written without touching disk."""


@dataclass
class InstallAgentFileOutcome:
    relpath: str
    action: str  # "created" | "skipped" | "overwritten" | "would_create" | "would_overwrite"
    reason: str = ""


@dataclass
class InstallAgentResult:
    repo_root: str
    file_outcomes: list[InstallAgentFileOutcome] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def created_count(self) -> int:
        return sum(1 for o in self.file_outcomes if o.action in ("created", "overwritten"))

    @property
    def skipped_count(self) -> int:
        return sum(1 for o in self.file_outcomes if o.action == "skipped")


class InstallAgentError(Exception):
    """Raised when the installer cannot proceed (bad inputs, kit not
    bundled, repo root unwritable)."""


def install_agent_kit(opts: InstallAgentOptions) -> InstallAgentResult:
    """Run the installer. Pure function modulo the disk writes."""
    if not opts.repo_root.is_dir():
        raise InstallAgentError(f"repo_root not found: {opts.repo_root}")

    kit_root = _resolve_kit_root()
    if not kit_root.is_dir():
        raise InstallAgentError(
            f"Autonomous-dev-system kit not found at {kit_root}. "
            "atlassiancli was not installed correctly."
        )

    repo_root = opts.repo_root.resolve()
    result = InstallAgentResult(repo_root=str(repo_root), dry_run=opts.dry_run)

    for src in _walk_kit(kit_root):
        rel = src.relative_to(kit_root)
        if _should_skip(rel):
            continue
        target_rel = _retarget(rel)
        target = repo_root / target_rel
        rel_str = str(target_rel)

        if target.exists() and not opts.force:
            result.file_outcomes.append(
                InstallAgentFileOutcome(relpath=rel_str, action="skipped", reason="already exists")
            )
            continue

        action = (
            "would_create"
            if opts.dry_run and not target.exists()
            else "would_overwrite"
            if opts.dry_run
            else "overwritten"
            if target.exists()
            else "created"
        )

        if not opts.dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(src.read_bytes())
            if target.name in _EXECUTABLE_BASENAMES:
                target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        result.file_outcomes.append(InstallAgentFileOutcome(relpath=rel_str, action=action))

    result.next_steps = _next_steps()
    return result


def _resolve_kit_root() -> Path:
    """Find the shipped autonomous-dev-system kit via importlib.resources.

    Same approach as :func:`framework_bootstrap._resolve_template_root` —
    works in editable, wheel, and zipped installs.
    """
    from importlib.resources import as_file, files

    resource = files("atlassiancli") / "templates" / "autonomous-dev-system"
    with as_file(resource) as path:
        return Path(path)


def _walk_kit(root: Path):
    """Yield every regular file under ``root`` (any depth), sorted."""
    for path in sorted(root.rglob("*")):
        if path.is_file():
            yield path


def _should_skip(rel: Path) -> bool:
    """Skip kit-internal documentation that doesn't belong in a user repo."""
    return len(rel.parts) == 1 and rel.parts[0] in _KIT_ROOT_DOC_FILES


def _retarget(rel: Path) -> Path:
    """Map a kit-relative source path to the install-target relative path.

    - ``foo/bar.md.template`` → ``foo/bar.md`` (same as bootstrap)
    - ``sonar-project.properties.example`` → ``sonar-project.properties``
    - everything else → unchanged
    """
    if rel.suffix == ".template":
        return rel.with_suffix("")
    if rel.name == "sonar-project.properties.example":
        return rel.with_name("sonar-project.properties")
    return rel


def _next_steps() -> list[str]:
    return [
        "Customise the placeholders the kit ships with: <PROJECT_NAME>, "
        "<JIRA_PROJECT_KEY>, <your-site>, <CONFLUENCE_SPACE>, <LANGUAGE_STACK>, "
        "<SONAR_HOST>, <DEFAULT_BRANCH>, <TEAM_EMAIL>. The kit's README.md "
        "(in src/atlassiancli/templates/autonomous-dev-system/) lists each.",
        "Strip per-language sections in `.pre-commit-config.yaml` and "
        "`.github/copilot-instructions.md` that don't apply to your stack.",
        "Install pre-commit hooks: `pre-commit install && "
        "pre-commit install --hook-type commit-msg && "
        "pre-commit install --hook-type pre-push`.",
        "In VS Code, open the Command Palette and run `MCP: Sign In: atlassian` "
        "and `MCP: Sign In: github` to authenticate the agent's Atlassian + "
        "GitHub MCP servers.",
        "In Copilot Chat, run `@devcycle <ISSUE-KEY>` to drive the "
        "autonomous-dev workflow against a Jira story. The prompt's "
        "`mode: agent` frontmatter switches Copilot into agent mode "
        "automatically — no manual mode toggle needed.",
    ]
