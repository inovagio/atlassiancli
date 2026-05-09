# Example: doc-framework-product

Full doc-framework starter. Shows the complete `docs/<product>/` tree that
the `framework` subcommand operates on, plus the minimal project root
config.

## What this example shows

- A working `.docframework.yaml` with all required sections populated as
  placeholders.
- Skeletons for every doc handle the framework expects (`README.md`,
  `ARCHITECTURE.md`, `DESIGN_SPEC.md`, `ROADMAP.md`, `PARITY_LEDGER.md`,
  `IMPLEMENTATION_PLAN.md`, `product-identity.md`).
- Stub directories for ADRs, epics, story manifests, and evidence.
- One example manifest (`stories/manifests/S1.1.yaml`) that conforms to
  the schema in `application/framework_services/create_stories_service.py`.

## How to use

1. Copy this entire directory's contents into your project root.
2. Rename `docs/myproduct/` to your product handle (e.g. `docs/coreapi/`).
   The directory name **must equal** `product.id` inside
   `.docframework.yaml`.
3. Replace every `<PLACEHOLDER>` in `.docframework.yaml`.
4. Replace `<PROJECT-KEY>`, `<SPACE-KEY>`, `<your-site>` in
   `.atlassiancli.yaml`.
5. Set credentials per the [minimal-project example](../minimal-project/README.md).
6. Validate:

   ```bash
   atlassiancli framework bootstrap --product myproduct
   atlassiancli framework verify-stories --product myproduct
   ```

## Files

- `.env.example` — env-var template
- `.atlassiancli.yaml` — project defaults with `framework.enabled: true`
- `docs/myproduct/.docframework.yaml` — per-product framework config
- `docs/myproduct/*.md` — doc skeletons that sync to Confluence via
  `framework sync-docs`
- `docs/myproduct/adrs/` — Architecture Decision Records
- `docs/myproduct/epics/` — per-epic markdown
- `docs/myproduct/stories/manifests/S1.1.yaml` — example story manifest
- `docs/myproduct/evidence/` — evidence for closed stories
