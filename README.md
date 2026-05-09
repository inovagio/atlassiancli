# atlassiancli

A standalone, pip-installable, zero-pip-dep Python 3.12+ CLI for Atlassian
operations (Jira + Confluence) that any project can drop in and use. Works in
any project, copy-deployable, no environment-specific assumptions. The CLI is
also designed as agent-callable infrastructure for autonomous-development
workflows: AI coding agents that drive ticket-to-PR cycles invoke it to fetch
sprint stories, lint story quality, transition workflow states, post comments,
and sync repo docs to Confluence.

## Status

PR 1 of an 8-PR build plan. This release ships the package skeleton —
no subcommands yet. See [PLAN.md](PLAN.md) §8 for the full roadmap.

## Install

Once published to PyPI:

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
standard library is used. The optional `dev` extra adds `ruff`, `build`, and
`twine` for contributors.

## Quick start

```bash
atlassiancli --version
# atlassiancli 0.1.0
```

Subcommands (Atlassian basics, story analysis, doc-framework bridge) land in
PRs 3 through 5.

## Requirements

- Python 3.12 or newer
- pip

## Documentation

- [PLAN.md](PLAN.md) — full architecture, capability tiers, and the 8-PR
  build-out
- `docs/USAGE.md` — every subcommand with examples (forthcoming, PR 6)
- `docs/AGENT_INTEGRATION.md` — how AI coding agents call this CLI
  (forthcoming, PR 6)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup, test runner choices, and
linting.

## License

MIT — see [LICENSE](LICENSE).
