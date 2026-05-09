# Hpkg

_<one-sentence positioning of what Hpkg is + who it's for. Replace this line.>_

## Doc map

| File | Purpose |
|---|---|
| [`product-identity.md`](product-identity.md) | Commercial positioning, target buyer, category. |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Executive-summary architecture. |
| [`DESIGN_SPEC.md`](DESIGN_SPEC.md) | Normative specification. |
| [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) | Engineering plan, phases, gates. |
| [`ROADMAP.md`](ROADMAP.md) | Phased milestones. |
| [`PARITY_LEDGER.md`](PARITY_LEDGER.md) | Gap analysis vs comparable competitor / parent. |
| [`adrs/`](adrs/) | Architecture decision records. |
| [`epics/`](epics/) | Epic specs. |
| [`stories/manifests/`](stories/manifests/) | YAML story manifests (drives the Jira bridge). |
| [`evidence/`](evidence/) | Closure evidence per story. |

## Status

_<current development phase / ship date / who is on point>_

## Operating rhythm

- **Stories**: managed via `atlassiancli framework create-stories --product hpkg`.
- **Confluence**: `atlassiancli framework sync-docs --product hpkg` after editing markdown.
- **Parity**: `atlassiancli framework verify-stories --product hpkg` should be green before merge.
