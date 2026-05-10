"""``framework adopt`` — register a project that already has prose docs.

Pairs with :mod:`framework_bootstrap` (which scaffolds new doc trees from
templates) and :mod:`sop_autogen` (which writes stack-tuned generic SOPs
for greenfield projects). ``adopt`` is the third onboarding mode: for a
project that already has rich, hand-authored prose docs (Mnemos is the
canonical example), generate a SOP manifest that *references* the
existing prose by file path + heading anchor instead of duplicating
content into generic templates.

Concrete output for ``framework adopt --product <X>``:

* ``docs/<X>/sops/sop-manifest.yaml`` — minimal story-phase rules, one
  per SOP category (01-06). Each rule's ``description`` and
  ``on_violation.fix_hint`` point at the matching prose file(s) found
  by heading-keyword scan.
* ``docs/<X>/sops/01..06-<name>.sop.md`` — six wrapper SOP files. Each
  is a one-page signpost: a short paragraph + a list of prose-file
  references. Operators are expected to refine these by hand once the
  scaffold is in place.

The scaffolder is deliberately conservative. It does not parse prose
content, it does not extract rules, and it does not try to "merge"
existing SOPs. Heading-keyword matching against canonical prose-file
locations (``ARCHITECTURE.md``, ``SECURITY.md``, etc.) covers the
common case; everything else is the operator's editorial decision.

Idempotent: existing files are skipped unless ``force=True``. Dry-run
mode reports what would be written without touching disk. Both flags
mirror :mod:`framework_bootstrap`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# SOP categories shipped by autonomous-dev-system. Order is significant
# (matches the 01..06 prefix in the wrapper filenames).
_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("01", "architecture", "Architecture"),
    ("02", "security", "Security"),
    ("03", "code-quality", "Code Quality"),
    ("04", "testing", "Testing"),
    ("05", "logging", "Logging"),
    ("06", "monitoring", "Monitoring"),
)

# Heading-keyword sets per category. A prose file's headings are scanned
# (# / ## / ### lines) and the heading text is lowercased + checked for
# any of these keywords. False positives are preferable to false
# negatives: it's easy for an operator to delete an over-eager
# reference; a missed reference is silent.
_KEYWORDS: dict[str, tuple[str, ...]] = {
    "01": ("architecture", "design", "layer", "module", "structure", "component", "boundary"),
    "02": ("security", "auth", "encryption", "secret", "compliance", "threat", "ssrf", "csrf"),
    "03": (
        "code quality",
        "code style",
        "convention",
        "naming",
        "lint",
        "review",
        "anti-pattern",
    ),
    "04": ("testing", "test plan", "coverage", "qa", "quality assurance", "fixture", "regression"),
    "05": ("logging", "log ", "audit log", "tracing", "structured log"),
    "06": (
        "monitoring",
        "metric",
        "alert",
        "dashboard",
        "telemetry",
        "observability",
        "sli",
        "slo",
    ),
}

# Prose files we expect at the docs/<product>/ root. Matching is by
# basename so we pick up sibling specialty files (SECURITY.md, etc.)
# even when the operator has authored them outside the canonical floor.
_HEADING_RE = re.compile(r"^#{1,3}\s+(.+?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class AdoptOptions:
    product_id: str
    repo_root: Path = Path(".")
    force: bool = False
    dry_run: bool = False


@dataclass
class AdoptFileOutcome:
    relpath: str
    action: str  # "created" | "skipped" | "overwritten" | "would_create" | "would_overwrite"
    reason: str = ""


@dataclass(frozen=True)
class FoundReference:
    """One prose-file heading that matched a SOP category."""

    file_relpath: str
    heading_text: str
    anchor: str


@dataclass
class AdoptResult:
    product_id: str
    docs_dir: str
    file_outcomes: list[AdoptFileOutcome] = field(default_factory=list)
    matches_by_category: dict[str, list[FoundReference]] = field(default_factory=dict)
    next_steps: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def created_count(self) -> int:
        return sum(1 for o in self.file_outcomes if o.action in ("created", "overwritten"))

    @property
    def skipped_count(self) -> int:
        return sum(1 for o in self.file_outcomes if o.action == "skipped")


class AdoptError(Exception):
    """Raised when adopt cannot proceed (product not bootstrapped, no
    prose found, etc.)."""


def adopt_product(opts: AdoptOptions) -> AdoptResult:
    """Run the adopter. Pure function modulo the disk writes."""
    if not opts.product_id:
        raise AdoptError("product_id must be a non-empty string")
    docs_dir = (opts.repo_root / "docs" / opts.product_id).resolve()
    if not docs_dir.is_dir():
        raise AdoptError(
            f"docs/{opts.product_id}/ does not exist. Run "
            f"`atlassiancli framework bootstrap --product {opts.product_id}` "
            "first to create the doc tree, OR author at least the "
            "framework's mandatory floor (README.md + product-identity.md "
            "+ ARCHITECTURE.md) before running adopt."
        )

    matches_by_category = _scan_prose(docs_dir)
    if not any(matches_by_category.values()):
        raise AdoptError(
            f"No SOP-relevant prose headings found under docs/{opts.product_id}/. "
            "adopt expects at least one heading matching the keyword set "
            "for one of the six SOP categories — see the module docstring "
            "for the keyword sets. If your prose is structured differently, "
            "use `framework bootstrap --product <X>` to scaffold from "
            "templates and edit them."
        )

    sops_dir = docs_dir / "sops"
    result = AdoptResult(
        product_id=opts.product_id,
        docs_dir=str(docs_dir),
        matches_by_category=matches_by_category,
        dry_run=opts.dry_run,
    )

    manifest_target = sops_dir / "sop-manifest.yaml"
    manifest_body = _render_manifest(opts.product_id, matches_by_category)
    _emit(result, sops_dir, manifest_target, manifest_body, opts)

    for code, slug, label in _CATEGORIES:
        wrapper_target = sops_dir / f"{code}-{slug}.sop.md"
        wrapper_body = _render_wrapper(label, matches_by_category.get(code, []))
        _emit(result, sops_dir, wrapper_target, wrapper_body, opts)

    result.next_steps = _next_steps(opts.product_id)
    return result


def _scan_prose(docs_dir: Path) -> dict[str, list[FoundReference]]:
    """Walk top-level + one-level-deep .md files, match headings to SOPs.

    The walk is intentionally shallow. Going deeper picks up
    transcripts, runbooks, and other content that's rarely the
    canonical SOP source; better to under-match than to add noise the
    operator has to delete.
    """
    matches: dict[str, list[FoundReference]] = {code: [] for code, _, _ in _CATEGORIES}
    for md in sorted(docs_dir.glob("*.md")) + sorted(docs_dir.glob("*/*.md")):
        if "sops/" in str(md.relative_to(docs_dir)):
            continue
        rel = md.relative_to(docs_dir.parent.parent)
        try:
            text = md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for heading in _HEADING_RE.findall(text):
            lowered = heading.lower()
            for code, keywords in _KEYWORDS.items():
                if any(kw in lowered for kw in keywords):
                    matches[code].append(
                        FoundReference(
                            file_relpath=str(rel),
                            heading_text=heading.strip(),
                            anchor=_anchor(heading),
                        )
                    )
    # Deduplicate within each category — same file + heading shouldn't
    # appear twice when the heading happens to match multiple keywords.
    for code in matches:
        seen: set[tuple[str, str]] = set()
        deduped: list[FoundReference] = []
        for ref in matches[code]:
            key = (ref.file_relpath, ref.anchor)
            if key not in seen:
                seen.add(key)
                deduped.append(ref)
        matches[code] = deduped
    return matches


def _anchor(heading_text: str) -> str:
    """Lowercase, strip non-word, replace spaces with hyphens.

    Mirrors GitHub-flavoured anchor generation closely enough for
    fix_hint URLs to resolve in markdown viewers. Imperfect for
    headings with unusual punctuation, but the operator can edit the
    manifest if a specific anchor matters.
    """
    text = heading_text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s+", "-", text.strip())
    return text


def _render_manifest(product_id: str, matches: dict[str, list[FoundReference]]) -> str:
    lines = [
        "# Generated by `atlassiancli framework adopt`. Edit by hand to refine.",
        "version: 1",
        "project:",
        f"  name: {product_id}",
        "rules:",
    ]
    for code, slug, label in _CATEGORIES:
        refs = matches.get(code, [])
        primary = refs[0] if refs else None
        ref_str = (
            f"docs/{product_id}/{primary.file_relpath.split(f'docs/{product_id}/')[-1] if f'docs/{product_id}/' in primary.file_relpath else primary.file_relpath}"
            if primary
            else f"docs/{product_id}/<authoritative-file>.md"
        )
        rule_id = f"{slug}.story.section_required"
        lines.extend(
            [
                f"  - id: {rule_id}",
                f'    sop: "{code}"',
                f'    description: "Stories must include a {label} section. '
                f'Canonical rules live in {ref_str}."',
                "    severity: major",
                "    phase: story",
                "    match:",
                f'      required_section: "{label}"',
                "    on_violation:",
                f'      message: "Story missing required {label!r} section."',
                f'      fix_hint: "Add a {label!r} section. See {ref_str} for what to include."',
            ]
        )
    return "\n".join(lines) + "\n"


def _render_wrapper(label: str, refs: list[FoundReference]) -> str:
    body = [
        "<!-- Generated by `atlassiancli framework adopt`. Refine by hand. -->",
        f"# {label}",
        "",
        f"Canonical content for **{label}** lives in the project's prose docs. "
        "This file is a signpost; refer to the linked sources for rule "
        "definitions, examples, and rationale. Update this list whenever "
        "the underlying prose moves.",
        "",
    ]
    if refs:
        body.append("## Authoritative sources")
        body.append("")
        for ref in refs:
            body.append(f"- [{ref.heading_text}]({_relpath_for_link(ref)}#{ref.anchor})")
        body.append("")
    else:
        body.append(
            f"_No prose headings matched the {label} keyword set. Author a "
            "matching section in your existing docs (or in a new file) and "
            "re-run `atlassiancli framework adopt --force`._"
        )
        body.append("")
    return "\n".join(body)


def _relpath_for_link(ref: FoundReference) -> str:
    # Wrapper SOPs sit at docs/<product>/sops/, so links to siblings
    # need to climb one level. References we found are relative to the
    # repo root (e.g. ``docs/mnemos/ARCHITECTURE.md``), and we want to
    # render them as ``../ARCHITECTURE.md`` for the wrapper file.
    parts = Path(ref.file_relpath).parts
    if len(parts) >= 2 and parts[0] == "docs":
        return "../" + "/".join(parts[2:])
    return ref.file_relpath


def _emit(
    result: AdoptResult,
    parent_dir: Path,
    target: Path,
    body: str,
    opts: AdoptOptions,
) -> None:
    rel = target.relative_to(target.parent.parent)
    rel_str = str(rel)
    if target.exists() and not opts.force:
        result.file_outcomes.append(
            AdoptFileOutcome(relpath=rel_str, action="skipped", reason="already exists")
        )
        return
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
        parent_dir.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    result.file_outcomes.append(AdoptFileOutcome(relpath=rel_str, action=action))


def _next_steps(product_id: str) -> list[str]:
    return [
        f"Review docs/{product_id}/sops/sop-manifest.yaml. The generated "
        "rules are minimal placeholders — refine the descriptions, "
        "severities, and match clauses to fit your team's actual gate.",
        f"Review docs/{product_id}/sops/01..06-*.sop.md wrapper files. "
        "Each links to the prose-file headings adopt found; remove "
        "false positives and add references adopt missed.",
        f"Run `atlassiancli framework sop-validate-manifest --manifest "
        f"docs/{product_id}/sops/sop-manifest.yaml` to confirm the "
        "schema parses cleanly.",
        f"Run `atlassiancli framework sop-commit-gate --manifest "
        f"docs/{product_id}/sops/sop-manifest.yaml` against a sample "
        "story to see the gate fire.",
    ]
