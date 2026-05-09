#!/usr/bin/env bash
#
# sop-commit-gate.sh — Phase 6 / pre-commit blocking gate for the autonomous
# development system. Reads sops/sop-manifest.yaml, runs each rule whose
# `phase` includes `commit`, and exits non-zero if any blocking rule fires.
#
# Usage:
#   ./scripts/sop-commit-gate.sh                    # gate the staged diff
#   ./scripts/sop-commit-gate.sh --self-test        # check the manifest itself parses
#   ./scripts/sop-commit-gate.sh --json             # machine-readable output (for agents)
#   ./scripts/sop-commit-gate.sh --manifest <path>  # use a non-default manifest
#
# Wiring:
#   - .pre-commit-config.yaml entry calls this script (see template)
#   - DevCycle Phase 6 calls this script and reads exit code + JSON output
#
# Exit codes:
#   0   no blocking findings
#   1   one or more blocking rules fired
#   2   manifest missing / unparseable / invocation error

set -euo pipefail

MANIFEST="sops/sop-manifest.yaml"
EMIT_JSON=0
SELF_TEST=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --manifest) MANIFEST="$2"; shift 2 ;;
        --json) EMIT_JSON=1; shift ;;
        --self-test) SELF_TEST=1; shift ;;
        -h|--help)
            sed -n '2,20p' "$0"
            exit 0
            ;;
        *)
            echo "unknown arg: $1" >&2
            exit 2
            ;;
    esac
done

if [[ ! -f "$MANIFEST" ]]; then
    echo "sop-commit-gate: manifest not found at $MANIFEST" >&2
    exit 2
fi

# We delegate parsing + rule execution to the atlassiancli machinery so the
# regex / required_section / shell semantics stay consistent between the
# Phase-2 story check and the Phase-6 commit gate. atlassiancli ships a
# reusable manifest runner; if it isn't installed the script falls back to
# a minimal pure-bash runner that handles the most common rule shapes.

# Prefer the atlassiancli machine runner when it ships the SOP subcommands.
# Probe quietly; only delegate if the subcommand actually exists. This lets
# the gate work today (atlassiancli without SOP support) and seamlessly
# upgrade once the analyzer PR ships those subcommands.
if command -v atlassiancli >/dev/null 2>&1; then
    if atlassiancli framework sop-commit-gate --help >/dev/null 2>&1; then
        if [[ "$SELF_TEST" -eq 1 ]]; then
            atlassiancli framework sop-validate-manifest --manifest "$MANIFEST"
            exit $?
        fi
        if [[ "$EMIT_JSON" -eq 1 ]]; then
            atlassiancli --json framework sop-commit-gate --manifest "$MANIFEST"
        else
            atlassiancli framework sop-commit-gate --manifest "$MANIFEST"
        fi
        exit $?
    fi
    # atlassiancli is installed but pre-SOP-analyzer; fall through to the
    # bash + python fallback below.
fi

# ---------------------------------------------------------------------------
# Fallback minimal runner — used when atlassiancli isn't on PATH. Handles
# `regex` and `shell` rules; required_section rules are story-only and not
# evaluated here.
# ---------------------------------------------------------------------------

if [[ "$SELF_TEST" -eq 1 ]]; then
    # Smoke check: the manifest must at least be readable.
    if [[ -r "$MANIFEST" ]]; then
        echo "sop-commit-gate: manifest readable at $MANIFEST"
        exit 0
    fi
    exit 2
fi

STAGED_FILES=$(git diff --cached --name-only --diff-filter=ACMR 2>/dev/null || true)
if [[ -z "$STAGED_FILES" ]]; then
    echo "sop-commit-gate: no staged files; nothing to check."
    exit 0
fi

VIOLATIONS=()

# Walk each rule block separated by blank lines, looking for `phase: commit`
# entries with a `regex:` or `shell:` match. This is a best-effort fallback;
# the canonical runner is the atlassiancli command above.
python3 - "$MANIFEST" "$STAGED_FILES" <<'PY'
import sys, re, subprocess, fnmatch, os
from pathlib import PurePosixPath


def path_matches(file_path: str, pattern: str) -> bool:
    """Glob match that understands ``**`` (recursive any-segments).

    fnmatch alone treats ``*`` as "any except /", so ``**/*`` won't match
    a top-level file. We special-case ``**/*`` and ``**`` and otherwise
    delegate to :class:`pathlib.PurePosixPath.match`.
    """
    if pattern in ("**/*", "**"):
        return True
    try:
        if PurePosixPath(file_path).match(pattern):
            return True
    except (ValueError, NotImplementedError):
        pass
    # Fallback: drop a leading ``**/`` so e.g. ``**/*.py`` matches ``a.py``.
    if pattern.startswith("**/"):
        if PurePosixPath(file_path).match(pattern[3:]):
            return True
    return fnmatch.fnmatch(file_path, pattern)

manifest_path = sys.argv[1]
staged = [f for f in sys.argv[2].splitlines() if f.strip()]

# Naive YAML loader — handles only the subset used by our manifest. We avoid
# the PyYAML dependency to keep the gate runnable in zero-dep environments.
def load_rules(path):
    rules = []
    cur = None
    indent_stack = []
    with open(path) as f:
        for raw in f:
            line = raw.rstrip("\n")
            stripped = line.lstrip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(line) - len(stripped)
            if stripped.startswith("- id:"):
                if cur is not None:
                    rules.append(cur)
                cur = {"id": stripped.split(":",1)[1].strip().strip('"').strip("'")}
                indent_stack = [(indent, cur)]
                continue
            if cur is None:
                continue
            if ":" in stripped:
                key, _, value = stripped.partition(":")
                key = key.strip(); value = value.strip()
                # nested under match: / on_violation:
                while indent_stack and indent <= indent_stack[-1][0]:
                    indent_stack.pop()
                target = indent_stack[-1][1] if indent_stack else cur
                if value == "":
                    target[key] = {}
                    indent_stack.append((indent, target[key]))
                else:
                    if value.startswith('"') and value.endswith('"'):
                        # YAML doublequoted: process backslash escapes the
                        # same way Python does (\\ -> \, \" -> ", \n -> LF,
                        # \t -> tab). Falling back to bytes->encode-roundtrip
                        # keeps unicode escapes working too.
                        try:
                            value = value[1:-1].encode("utf-8").decode("unicode_escape")
                        except UnicodeDecodeError:
                            value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        # YAML singlequoted: only '' -> ' is an escape.
                        value = value[1:-1].replace("''", "'")
                    elif value.startswith("[") and value.endswith("]"):
                        value = [v.strip().strip('"').strip("'") for v in value[1:-1].split(",") if v.strip()]
                    target[key] = value
        if cur is not None:
            rules.append(cur)
    return rules

rules = load_rules(manifest_path)
violations = []

for rule in rules:
    if rule.get("phase") not in ("commit", "both"):
        continue
    severity = rule.get("severity", "blocking")
    match = rule.get("match", {})
    rid = rule.get("id", "<unnamed>")
    on_violation = rule.get("on_violation", {})
    msg = on_violation.get("message", rule.get("description", rid))
    fix = on_violation.get("fix_hint", "")
    triggered = False

    if "shell" in match:
        cmd = match["shell"]
        try:
            subprocess.run(["bash", "-c", cmd], check=True, capture_output=True)
        except subprocess.CalledProcessError:
            triggered = True
    elif "regex" in match:
        regex = re.compile(match["regex"])
        paths = match.get("paths") or ["**/*"]
        excludes = match.get("exclude_paths") or []
        if isinstance(paths, str):
            paths = [paths]
        if isinstance(excludes, str):
            excludes = [excludes]
        targets = []
        for f in staged:
            if any(path_matches(f, p) for p in excludes):
                continue
            if any(path_matches(f, p) for p in paths):
                targets.append(f)
        for f in targets:
            try:
                with open(f, "r", errors="ignore") as fh:
                    if regex.search(fh.read()):
                        triggered = True
                        violations.append((severity, rid, f, msg, fix))
                        break
            except FileNotFoundError:
                pass
        if triggered:
            continue
    if triggered:
        violations.append((severity, rid, None, msg, fix))

blocking = [v for v in violations if v[0] == "blocking"]
warnings = [v for v in violations if v[0] != "blocking"]

if not violations:
    print("sop-commit-gate: PASS — no findings.")
    sys.exit(0)

print(f"sop-commit-gate: {len(blocking)} blocking, {len(warnings)} warning")
for sev, rid, where, msg, fix in violations:
    where_part = f" [{where}]" if where else ""
    print(f"  - {sev:8s} {rid}{where_part}")
    print(f"      {msg}")
    if fix:
        print(f"      → {fix}")

sys.exit(1 if blocking else 0)
PY
