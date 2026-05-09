# Example: minimal-project

A bare-bones layout for projects that want **Jira and Confluence operations
only** — no doc-framework bridge, no per-product manifests.

## What this example shows

- The minimum config needed to run the Tier 1 + Tier 2 subcommands.
- An `.env.example` you copy to `.env` and populate.
- An `.atlassiancli.yaml` with project-level defaults so you don't have to
  pass `--project` / `--space` on every command.

## How to use

1. Copy this directory's contents into your project root.
2. `cp .env.example .env`, fill in your credentials, add `.env` to
   `.gitignore`.
3. Replace `<PROJECT-KEY>`, `<SPACE-KEY>`, `<your-site>` in `.atlassiancli.yaml`.
4. Verify:

   ```bash
   atlassiancli --version
   atlassiancli sprint current --board <YOUR-BOARD-ID>
   ```

## Files

- `.env.example` — env-var template (copy to `.env`)
- `.atlassiancli.yaml` — project defaults
