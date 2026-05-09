# atlassiancli — Build Plan

**Status:** PROPOSAL — drafted 2026-05-09
**Repo:** https://github.com/inovagio/atlassiancli

## 1. Vision

A standalone, pip-installable, zero-pip-dep Python CLI for Atlassian operations (Jira + Confluence) that any project can drop in and use. Works in any project, copy-deployable, no environment-specific assumptions.

Three capability tiers:

1. **Atlassian basics** — create / analyse / transition issues; sprint operations; reporting; Confluence page CRUD; markdown-to-Confluence import
2. **Doc framework bridge** — manifest-driven Jira story creation, parity verification, reverse-sync, repo-markdown to Confluence sync
3. **Project bootstrap** — end-to-end procedure for adopting the doc framework on a new project

## 2. Architecture

DDD-layered Python package. Each layer has a single responsibility:

- **Domain** — value objects, repository interfaces, service interfaces. Pure business logic; no I/O.
- **Application** — use-case services that orchestrate domain operations. Accept request DTOs, return response DTOs.
- **Infrastructure** — concrete adapters: HTTP clients, YAML codec, markdown formatter, config loader, env parser.
- **CLI** — argparse-based command handlers that adapt CLI args to application service calls.

A composition root wires dependencies once at startup. Tests can substitute alternate adapters for any layer.

## 3. Constraints

1. **Zero pip dependencies at runtime.** Python 3.10+ standard library only.
2. **Self-contained.** All capabilities live inside the `atlassiancli/` package. No imports outside the package + stdlib.
3. **Project-agnostic.** No hardcoded project keys, page ids, or organisational assumptions. Everything that varies per consuming project lives in config files.
4. **Copy-deployable.** A user can `cp -R src/atlassiancli/ <their-project>/` and it works without further setup beyond credentials + a project config.
5. **Pip-installable.** `pip install atlassiancli` (after publish) provides the same capability via the standard Python packaging path.

## 4. Target structure

```
atlassiancli/
├── README.md                            # what it is, install, quick start
├── LICENSE                              # MIT
├── PLAN.md                              # this file
├── pyproject.toml                       # PEP 517/518, console entry, no runtime deps
├── .gitignore
├── docs/
│   ├── USAGE.md                         # every subcommand
│   ├── RUNBOOK.md                       # operational procedures
│   ├── ARCHITECTURE.md                  # DDD layered overview
│   └── EXAMPLES/
│       ├── minimal-project/             # Jira-only starter config
│       ├── doc-framework-product/       # full doc-framework config + sample manifests
│       └── README.md
├── src/
│   └── atlassiancli/
│       ├── __init__.py
│       ├── __main__.py                  # python -m atlassiancli
│       ├── cli/
│       │   ├── __init__.py
│       │   ├── main.py                  # argparse + subcommand dispatch
│       │   ├── handlers/
│       │   │   ├── issues.py            # create / analyse / transition / delete
│       │   │   ├── sprints.py           # sprint ops, balance, goals
│       │   │   ├── confluence.py        # page CRUD, import, formatting
│       │   │   ├── reporting.py         # quality, velocity, themes, health
│       │   │   ├── product_docs.py      # generic doc-structure scaffolding
│       │   │   └── framework.py         # doc-framework bridge subcommands
│       │   └── composition_root.py
│       ├── domain/
│       │   ├── __init__.py
│       │   ├── value_objects.py         # IssueKey, ConfluencePageId, etc.
│       │   ├── models.py                # Epic, Story, Task, ConfluencePage
│       │   ├── repositories.py          # IIssueRepository, IConfluenceRepository
│       │   ├── services.py              # domain service interfaces
│       │   └── framework/
│       │       ├── __init__.py
│       │       ├── value_objects.py     # ProductHandle, DocHandle, EpicKey
│       │       └── config.py            # ProductFrameworkConfig dataclass
│       ├── application/
│       │   ├── __init__.py
│       │   ├── dtos.py                  # request / response DTOs
│       │   ├── services.py              # use-case orchestration
│       │   └── framework_services.py    # framework-specific use cases
│       └── infrastructure/
│           ├── __init__.py
│           ├── http_client.py           # stdlib urllib base
│           ├── jira_client.py           # uses http_client
│           ├── confluence_client.py     # uses http_client
│           ├── markdown_formatter.py    # markdown → Confluence storage XHTML
│           ├── yaml_codec.py            # pure-Python YAML parser + writer
│           ├── env_loader.py            # stdlib .env parser
│           ├── config.py                # uses env_loader
│           └── framework_config.py      # .docframework.yaml loader
└── tests/
    ├── unit/
    └── integration/
```

## 5. Pure-Python implementations

The constraint "zero pip deps" forces us to provide our own implementations of three things commonly outsourced to PyPI packages:

### 5.1 YAML parser + writer (`infrastructure/yaml_codec.py`)

Subset supported (sufficient for typical config + manifest files):

- Mappings (`key: value`), nested
- Block sequences (`- item`), nested
- Compact-mapping-in-sequence (`- key: val\n  key2: val2`)
- Flow-style sequences (`[A, B, C]`)
- Scalars: null / bool / int / float / string
- Single-quoted + double-quoted strings (with `\n`, `\t`, `\r`, `\\`, `\"` escapes)
- Block literal scalars (`|` with `|-` strip and clip default)
- Comments (`#`, after whitespace, not inside quoted strings)
- Document separators (`---` / `...`) — ignored
- `${VAR:-default}` env expansion (configurable)

Not supported (none typically used in config / manifest YAML):

- Anchors (`&name`) and aliases (`*name`)
- Tags (`!!str`)
- Multi-document streams
- Folded scalars (`>`)
- Flow-style mappings (`{key: val}`)

Estimated size: ~400-500 lines.

The parser produces standard Python types (`dict / list / str / int / float / bool / None`) — drop-in replacement for what `yaml.safe_load` returns. The writer emits canonical YAML.

### 5.2 HTTP client (`infrastructure/http_client.py`)

A small `HttpClient` class wrapping `urllib.request`:

- Methods: `get`, `post`, `put`, `delete`
- JSON body encode + response decode helpers
- Basic auth via `Authorization` header (drop-in for `requests.auth.HTTPBasicAuth`)
- Stable error type that wraps `urllib.error.HTTPError` with the response body for diagnostics
- Configurable timeout per call

Estimated size: ~150 lines.

### 5.3 `.env` file parser (`infrastructure/env_loader.py`)

Load `.env` files into `os.environ`:

- `KEY=VALUE` lines
- Comments (`#`)
- Empty lines
- Single-quoted and double-quoted values
- Variable expansion `${VAR}` (configurable)
- Override-vs-respect-existing controls

Estimated size: ~50 lines.

## 6. Capabilities

### 6.1 Atlassian basics (Tier 1)

```
atlassiancli create epic --title "..."             # Create Jira epic
atlassiancli create story --epic <KEY> --title ...  # Create story under an epic
atlassiancli create task --story <KEY> --title ...  # Create task under a story
atlassiancli create version --project <KEY> ...     # Create a release version
atlassiancli analyse lint --issue <KEY>             # Lint issue quality
atlassiancli analyse atomicity --issue <KEY>        # Check story atomicity
atlassiancli transition <KEY> --to "In Progress"    # Workflow transition
atlassiancli delete --issue <KEY>                   # Delete an issue
atlassiancli sprint move --to <ID> <KEY>...         # Move issues to a sprint
atlassiancli sprint goals --board <ID>              # Generate sprint goals
atlassiancli sprint split --story <KEY>             # Split a story into subtasks
atlassiancli sprint balance --board <ID>            # Balance sprint capacity
atlassiancli report quality --project <KEY>         # Story quality roll-up
atlassiancli report velocity --board <ID>           # Velocity metrics
atlassiancli report health --project <KEY>          # Backlog health
atlassiancli report themes --project <KEY>          # Theme distribution
atlassiancli docs create --space <KEY> --title ...  # Create a Confluence page
atlassiancli docs import --file <md>                # Import markdown to Confluence
atlassiancli docs sync --page <ID> --file <md>      # Sync a markdown file to a page
atlassiancli product-docs scaffold --product <handle>  # Generate baseline doc structure
```

### 6.2 Doc framework bridge (Tier 2)

```
atlassiancli framework create-stories --product <handle>
atlassiancli framework verify-stories --product <handle>
atlassiancli framework reverse-sync   --product <handle> [--epic <ID>]
atlassiancli framework sync-docs      --product <handle> [--doc <HANDLE>]
atlassiancli framework bootstrap      --product <handle>
```

The `framework` subcommand reads `.docframework.yaml` (per-product config: jira label namespace, summary prefix, epic key map, Confluence hub page id, doc-page id map). The bridge logic walks story manifests under `<repo>/docs/<product>/stories/manifests/*.yaml` and reconciles with Jira; walks markdown docs under `<repo>/docs/<product>/*.md` and syncs to Confluence.

### 6.3 Project bootstrap (Tier 3)

`framework bootstrap --product <handle>` runs the full procedure for adopting the doc framework in a project that doesn't have it yet:

1. Confirm prerequisites (auth env vars set, repo writable)
2. Reserve a Confluence hub page if not configured
3. Create epics in Jira if not configured
4. Generate skeleton `.docframework.yaml`
5. Generate skeleton `docs/<product>/` directory structure
6. Run initial parity verification

## 7. Configuration model

Each consuming project provides:

### 7.1 Authentication

Either env vars (preferred for CI):

```
ATLASSIAN_EMAIL=user@example.com
ATLASSIAN_TOKEN=<api token>
```

Or a `.env` file at the project root.

### 7.2 Project config (`.atlassiancli.yaml`)

Top-level CLI defaults for the project:

```yaml
atlassian:
  cloud_site: <site>.atlassian.net
  default_jira_project: <KEY>
  default_confluence_space: <KEY>

framework:
  enabled: true
  products_dir: docs                    # where docs/<product>/ trees live
```

### 7.3 Per-product framework config (`docs/<product>/.docframework.yaml`)

When using the framework subcommand, each product gets its own config:

```yaml
product:
  id: <handle>
  name: <Display Name>

jira:
  cloud_site: <site>.atlassian.net
  project_key: <KEY>
  default_assignee_email: <email>
  label_namespace: <handle>-ga-v1
  summary_prefix: "[<HANDLE>]"
  epics:
    E-01: <ISSUE-KEY>
    # ...

confluence:
  cloud_site: <site>.atlassian.net
  space_key: <KEY>
  hub_page_id: "<page id>"
  doc_pages:
    README: "<page id>"
    # ...

paths:
  manifests_dir: stories/manifests
  evidence_dir: evidence
  epic_docs_dir: epics
  adr_dir: adrs
```

This means atlassiancli has no knowledge of any specific project's labels, epic keys, or page ids — every consuming project provides its own.

## 8. Phased build-out (7 PRs)

Each PR lands a working subset.

### PR 1 — Bootstrap the package skeleton

Files:
- `pyproject.toml` (PEP 517/518; console entry `atlassiancli = "atlassiancli.cli.main:main"`; no runtime deps; dev deps optional)
- `src/atlassiancli/__init__.py` (`__version__`)
- `src/atlassiancli/__main__.py` (delegates to `cli.main`)
- `src/atlassiancli/cli/main.py` (minimal — `--version` prints; no subcommands yet)
- `.gitignore`
- `tests/test_smoke.py` (import + version check)
- `README.md` (replace placeholder)

Verification: `pip install -e .` in a venv; `atlassiancli --version` prints.

### PR 2 — stdlib infrastructure

Files added:
- `infrastructure/http_client.py`
- `infrastructure/yaml_codec.py`
- `infrastructure/env_loader.py`

Tests: round-trip every YAML construct, HTTP auth header / JSON helpers (mocked), `.env` parsing edge cases.

Verification: all unit tests pass with stdlib `unittest`.

### PR 3 — Atlassian-basics tier

Files added:
- `domain/{value_objects,models,repositories,services}.py`
- `application/{dtos,services}.py`
- `infrastructure/{jira_client,confluence_client,markdown_formatter,config}.py`
- `cli/handlers/{issues,sprints,confluence,reporting,product_docs}.py`
- `cli/composition_root.py`
- `cli/main.py` extended to register Tier-1 subcommands

Verification: every Tier-1 subcommand has `--help`; HTTP layer mocked in unit tests.

### PR 4 — Doc framework bridge tier

Files added:
- `domain/framework/{value_objects,config}.py`
- `application/framework_services.py`
- `infrastructure/framework_config.py`
- `cli/handlers/framework.py`

Tests: `.docframework.yaml` loading + validation; service-level tests with mocked clients; integration test against fixture manifest set with recorded HTTP responses.

Verification: `atlassiancli framework --help` lists 5 subcommands; bootstrap on an example product config succeeds.

### PR 5 — Documentation

Files added:
- `README.md` (install, quick start)
- `docs/USAGE.md` (every subcommand)
- `docs/RUNBOOK.md` (operational procedures)
- `docs/ARCHITECTURE.md` (DDD layered overview)
- `docs/EXAMPLES/minimal-project/` (Jira-only starter)
- `docs/EXAMPLES/doc-framework-product/` (full framework starter)

Verification: docs render cleanly on GitHub; example projects work when copied.

### PR 6 — CI + linting

Files added:
- `.github/workflows/ci.yml` (Python 3.10/3.11/3.12; lint with ruff; test; build wheel)
- `.github/workflows/release.yml` (on tag, publish to PyPI; gated)
- `pyproject.toml` extended with `[tool.ruff]`

Verification: CI green on push.

### PR 7 — pip-installable polish

Files added:
- `MANIFEST.in` (if needed for example data)
- Project metadata in `pyproject.toml` (description, classifiers, urls)
- `docs/INSTALL.md`

Verification:
- `python -m build` produces a wheel
- `pip install dist/atlassiancli-X.Y.Z-py3-none-any.whl` in a fresh venv works
- `atlassiancli framework --help` runs

## 9. Self-containment criteria

When all 7 PRs land, atlassiancli must satisfy:

- [ ] **Zero pip deps at runtime.** `pyproject.toml` `dependencies` is `[]`. `pip install atlassiancli` installs nothing from PyPI except stdlib-resolved packaging.
- [ ] **No imports outside `atlassiancli` + stdlib.** `grep -r "^import \|^from " src/atlassiancli/` shows only `import atlassiancli.*` and stdlib modules.
- [ ] **No project-specific hardcoded values.** All Jira project keys, Confluence space ids, page ids, label namespaces, summary prefixes come from config files, never source code.
- [ ] **Copy-deployable.** `cp -R src/atlassiancli/ /target/project/` then `python -m atlassiancli framework --help` works.
- [ ] **Pip-installable.** `python -m build` produces a wheel; `pip install <wheel>` works in fresh venv.

## 10. Open questions for the operator

Before PR 1 lands, please confirm:

1. **Repo layout** — `src/` (PEP 518 best practice for pip-installable) vs flat. **Default:** `src/`.
2. **Console entry-point name** — `atlassiancli` or shorter (`atl` / `axc`). **Default:** `atlassiancli`.
3. **Python version floor** — 3.9 / 3.10 / 3.11. **Default:** 3.10 (modern syntax: walrus, match, type-hint generics).
4. **Test framework** — `unittest` (stdlib) or `pytest` (3rd-party). Per the no-pip-dep rule, stdlib `unittest`. **Default:** `unittest`.
5. **Lint tool** — `ruff` is dev-time only, doesn't violate the rule. **Default:** `ruff`.
6. **Versioning scheme** — semver (`0.1.0` to start) vs calver. **Default:** semver.
7. **License** — MIT (already in repo). **Default:** keep MIT.
8. **Auth pattern** — `ATLASSIAN_EMAIL` + `ATLASSIAN_TOKEN` env vars with `.env` fallback. **Default:** confirmed.
9. **Auto-publish to PyPI on release** — gated by `release.yml` and a manual approval step on tag. **Default:** confirmed.
10. **Distribution name on PyPI** — `atlassiancli` (if available) or alternative (`atlassian-cli`, `inovagio-atlassiancli`, etc.).

## 11. Future enhancements (post-PR-7)

- **Profile system** — `~/.atlassiancli/profiles.yaml` for multiple Atlassian sites with `--profile <name>` switch.
- **MCP integration** — bridge atlassiancli to Anthropic's Model Context Protocol so it works as a Claude tool.
- **Plugin architecture** — third-party subcommands discovered via Python entry points.
- **Optional `cryptography` extra** — `pip install atlassiancli[crypto]` enables key-management subcommands.
- **`tomllib` config option** — Python 3.11+ stdlib TOML support as an alternative to YAML for the project config.
- **Async HTTP layer** — `asyncio`-based concurrent operations for bulk syncs.
