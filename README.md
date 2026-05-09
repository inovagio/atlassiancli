# atlassiancli

<!-- Once the first PyPI publish ships, uncomment:
[![PyPI version](https://img.shields.io/pypi/v/atlassiancli.svg)](https://pypi.org/project/atlassiancli/)
[![Python versions](https://img.shields.io/pypi/pyversions/atlassiancli.svg)](https://pypi.org/project/atlassiancli/)
-->

A standalone, pip-installable, zero-pip-dep Python 3.12+ CLI for Atlassian
operations (Jira + Confluence) that any project can drop in and use. Works in
any project, copy-deployable, no environment-specific assumptions.

## Why this exists

Most Atlassian tooling is either locked inside one organisation's monorepo
(non-portable) or pulls a tower of PyPI packages that fight every other
project's pinning policy. atlassiancli does three things in one tool —
day-to-day Jira + Confluence operations, story-quality analysis for AI-driven
development, and a bridge between repo-resident docs and Confluence — with
**zero runtime pip dependencies** (Python standard library only). It is also
designed as agent-callable infrastructure: every analyse / write subcommand
emits a stable JSON envelope when invoked with `--json` and uses a fixed
exit-code contract so AI coding agents can drive ticket-to-PR cycles.

## Install

When published to PyPI:

```bash
pip install atlassiancli
```

For local development from a clone:

```bash
git clone https://github.com/inovagio/atlassiancli.git
cd atlassiancli
pip install -e ".[dev]"
```

The runtime install pulls **zero** third-party packages — only the Python
standard library is used. The optional `dev` extra adds `ruff`, `build`,
`twine`, and `mypy` for contributors.

**Requirements:** Python 3.12 or newer.

For a full setup walkthrough — auth, project bootstrap, troubleshooting,
optional GitHub Actions / pre-commit / cron integrations — see
[docs/INSTALL.md](docs/INSTALL.md).

## Quick start

A five-minute walk from zero to a working agent-friendly setup.

```bash
# 1. Set credentials (env vars are the easiest path; .env file also works)
export ATLASSIAN_EMAIL=you@example.com
export ATLASSIAN_TOKEN=<atlassian api token>
export ATLASSIAN_SITE=<your-site>.atlassian.net

# 2. Find the active sprint on a board
atlassiancli sprint current --board 42

# 3. Lint a story against the AI-implementable schema
atlassiancli analyze lint PROJ-247

# 4. Verify per-product YAML manifests against Jira (doc-framework users)
atlassiancli framework verify-stories --product myproduct
```

Most commands also take `--json` for machine consumption. See
[docs/AGENT_INTEGRATION.md](docs/AGENT_INTEGRATION.md) for the JSON schema and
exit-code contract that AI agents rely on.

## Capability tiers

atlassiancli ships four capability tiers. See [PLAN.md §1](PLAN.md) for the
full vision.

1. **Atlassian basics** — create epics / stories / tasks; transition,
   assign, comment, link-pr; sprint operations; Confluence page CRUD;
   markdown-to-Confluence import; quality / velocity / themes / health
   reports.
2. **Story analysis + enhancement** — `analyze lint|atomicity|description|architecture|ready|fetch`,
   `enhance` with `--dry-run` / `--apply`, story / epic templates. Every
   command supports `--json` and is read-only by default.
3. **Doc framework bridge** — `framework create-stories|verify-stories|reverse-sync|sync-docs|bootstrap`.
   Walks per-product YAML manifests under `docs/<product>/stories/manifests/`,
   reconciles them with Jira, and syncs repo markdown into Confluence.
4. **Project bootstrap** — the `framework bootstrap` subcommand validates
   the configured-state for a product so a project can adopt the framework
   in one shot.

## Documentation

- [PLAN.md](PLAN.md) — full architecture, capability tiers, and the 8-PR
  build-out
- [docs/INSTALL.md](docs/INSTALL.md) — install, auth, troubleshooting,
  and optional CI / pre-commit / cron integrations
- [docs/USAGE.md](docs/USAGE.md) — every subcommand with examples
- [docs/RUNBOOK.md](docs/RUNBOOK.md) — operational procedures (setup,
  daily flows, doc-framework operations, gotchas, verification gates)
- [docs/AGENT_INTEGRATION.md](docs/AGENT_INTEGRATION.md) — how AI coding
  agents call this CLI: JSON schema, exit-code contract, idempotency
  guarantees, recommended invocation patterns
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — DDD layered overview
- [docs/EXAMPLES/](docs/EXAMPLES/) — runnable starter projects
  (Jira-only, doc-framework, agent-driven workflow)
- [CHANGELOG.md](CHANGELOG.md) — release notes

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup, test runner choices, and
linting.

## License

MIT — see [LICENSE](LICENSE).
