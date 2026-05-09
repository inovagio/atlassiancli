#!/usr/bin/env bash
#
# sop-story-check.sh — Phase 2 SOP review wrapper. Verifies the story body
# carries the required sections each SOP demands. Calls atlassiancli's
# JSON adapter and exits non-zero on NOT_READY, so the autonomous-dev
# state machine can block on it.
#
# Usage:
#   ./scripts/sop-story-check.sh <ISSUE_KEY>
#   ./scripts/sop-story-check.sh <ISSUE_KEY> --manifest <path>
#   ./scripts/sop-story-check.sh <ISSUE_KEY> --json   # forward to agent
#
# Wiring:
#   - DevCycle Phase 2 step 2.6 calls this after `analyze ready`
#   - Exit code 0 = story READY against SOPs; 1 = NOT_READY; 2 = error
#
# Environment:
#   ATLASSIAN_URL / ATLASSIAN_EMAIL / ATLASSIAN_API_TOKEN must be set.

set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "usage: sop-story-check.sh <ISSUE_KEY> [--manifest <path>] [--json]" >&2
    exit 2
fi

ISSUE_KEY="$1"
shift

MANIFEST="sops/sop-manifest.yaml"
EMIT_JSON=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --manifest) MANIFEST="$2"; shift 2 ;;
        --json) EMIT_JSON=1; shift ;;
        *)
            echo "unknown arg: $1" >&2
            exit 2
            ;;
    esac
done

if ! command -v atlassiancli >/dev/null 2>&1; then
    echo "sop-story-check: atlassiancli not on PATH" >&2
    exit 2
fi

if [[ ! -f "$MANIFEST" ]]; then
    echo "sop-story-check: manifest not found at $MANIFEST" >&2
    exit 2
fi

# atlassiancli analyze sop is added in the SOP analyzer PR (PR 16 of the SOP
# rollout). Until that lands, this wrapper degrades gracefully to a coarser
# section-presence check that calls `analyze fetch` + greps the description.

if atlassiancli analyze sop --help >/dev/null 2>&1; then
    if [[ "$EMIT_JSON" -eq 1 ]]; then
        atlassiancli --json analyze sop "$ISSUE_KEY" --manifest "$MANIFEST"
        exit $?
    fi
    atlassiancli analyze sop "$ISSUE_KEY" --manifest "$MANIFEST"
    exit $?
fi

# ---------------------------------------------------------------------------
# Fallback path: parse required_section rules from the manifest and grep
# the rendered description.
# ---------------------------------------------------------------------------

DESC=$(atlassiancli --json analyze fetch "$ISSUE_KEY" 2>/dev/null \
    | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("metadata",{}).get("story",{}).get("description") or "")')

if [[ -z "$DESC" ]]; then
    echo "sop-story-check: could not fetch description for $ISSUE_KEY" >&2
    exit 2
fi

MISSING=()
while IFS= read -r section; do
    [[ -z "$section" ]] && continue
    if ! grep -qiE "^#{1,3}\s+$section\b" <<<"$DESC"; then
        MISSING+=("$section")
    fi
done < <(python3 - "$MANIFEST" <<'PY'
import sys, re
path = sys.argv[1]
in_match = False
with open(path) as f:
    for line in f:
        stripped = line.strip()
        if stripped.startswith("match:"):
            in_match = True
            continue
        if in_match and stripped.startswith("required_section:"):
            value = stripped.split(":",1)[1].strip().strip('"').strip("'")
            print(value)
            in_match = False
        elif stripped.startswith("- id:") or stripped.startswith("on_violation:"):
            in_match = False
PY
)

if [[ ${#MISSING[@]} -eq 0 ]]; then
    echo "sop-story-check: PASS — all required sections present in $ISSUE_KEY"
    exit 0
fi

echo "sop-story-check: NOT_READY — $ISSUE_KEY missing sections:"
for s in "${MISSING[@]}"; do
    echo "  - $s"
done
exit 1
