# atlassiancli — Migration Plan

**Status:** PROPOSAL — drafted 2026-05-09
**Author:** Brian Carver (with planning support)
**Source repo:** [inovagio/inovagio](https://github.com/inovagio/inovagio) — `scripts/atlassian_v3/` + `scripts/_docframework.py` + 4 bridge scripts
**Target repo:** [inovagio/atlassiancli](https://github.com/inovagio/atlassiancli) — this repo

## 1. Goal

Standalone, **pip-installable**, **zero-pip-dep** Python CLI for Atlassian (Jira + Confluence) operations, including the Inovagio doc-framework bridge. Self-contained — `pip install atlassiancli` (eventually) gives you the whole capability.

## 2. Constraints

1. **Don't remove anything from Inovagio.** Inovagio's `scripts/atlassian_v3/`, `scripts/_docframework.py`, and the four bridge scripts (`createproductstories.py`, `verifyproductstories.py`, `reversesyncproductmanifests.py`, `syncproductdocstoconfluence.py`) all keep working as-is.
2. **Self-contained in this repo.** No imports from Inovagio. No dependence on Inovagio C++ build artifacts (so no `_inovagio_yaml.py` ctypes wrapper — we write a pure-Python YAML codec instead).
3. **pip-installable** — `pyproject.toml` (PEP 517/518), src layout, console-script entry point.
4. **Zero pip deps** at runtime. Python 3.10+ stdlib only. Replace `requests`, `dotenv`, `cryptography`, etc. with stdlib equivalents (or vendor stdlib-only impls).
5. **Project-agnostic.** No hardcoded `INOV` project keys, hub page ids, or Mnemos-specific assumptions. All such values come from per-project `.docframework.yaml` config files.

## 3. Source artifacts (in Inovagio)

| Source path | Status | What we do |
|---|---|---|
| `scripts/atlassian_v3/` (43 Python files) | Mature DDD-architected CLI | **Copy** + adapt for new layout + strip Inovagio assumptions |
| `scripts/_docframework.py` (323 lines) | Shared library: ProductConfig + JiraClient + ConfluenceClient | **Copy** logic into atlassiancli's domain + infrastructure layers |
| `scripts/createproductstories.py` (467 lines) | Manifests → Jira | **Copy** + integrate as `framework create-stories` subcommand |
| `scripts/verifyproductstories.py` (95 lines) | Parity check | **Copy** + integrate as `framework verify-stories` subcommand |
| `scripts/reversesyncproductmanifests.py` (310 lines) | Jira → manifests | **Copy** + integrate as `framework reverse-sync` subcommand |
| `scripts/syncproductdocstoconfluence.py` (~360 lines) | Repo .md → Confluence | **Copy** + integrate as `framework sync-docs` subcommand |
| `scripts/_inovagio_yaml.py` (245 lines, ctypes wrapper around C ABI lib) | Inovagio-only | **DO NOT COPY.** Replace with pure-Python YAML codec (see §5.2). |
| `scripts/atlassian_v3/infrastructure/markdown_formatter.py` (447 lines, stdlib-only) | Self-contained | **Copy** verbatim into atlassiancli's infrastructure layer |
| `scripts/atlassian_v3/infrastructure/{jira,confluence}_client.py` | Use `requests` | **Copy** + migrate to stdlib `urllib` |
| `scripts/atlassian_v3/infrastructure/config.py` | Uses `dotenv` | **Copy** + migrate to stdlib + minimal handrolled `.env` parser |

## 4. Target structure

```
atlassiancli/
├── README.md                            # what it is, install, quick start
├── LICENSE                              # MIT (already present)
├── PLAN.md                              # this file
├── pyproject.toml                       # PEP 517/518, console entry, no deps
├── .gitignore                           # standard Python
├── docs/
│   ├── USAGE.md                         # every subcommand
│   ├── RUNBOOK.md                       # operational runbook (adapted from Inovagio's)
│   ├── ARCHITECTURE.md                  # DDD layered architecture overview
│   └── EXAMPLES/
│       ├── minimal-project/             # Jira-only starter
│       ├── doc-framework-product/       # full doc-framework product config
│       └── README.md                    # which example to copy
├── src/
│   └── atlassiancli/
│       ├── __init__.py
│       ├── __main__.py                  # python -m atlassiancli
│       ├── cli/
│       │   ├── __init__.py
│       │   ├── main.py                  # top-level argparse + subcommand dispatch
│       │   ├── handlers.py              # 24 existing handlers (copied + adapted)
│       │   ├── framework_handlers.py    # NEW — framework subcommands
│       │   └── composition_root.py      # DI wiring
│       ├── domain/
│       │   ├── __init__.py
│       │   ├── value_objects.py
│       │   ├── models.py
│       │   ├── repositories.py          # interfaces
│       │   ├── services.py              # interfaces
│       │   └── framework/
│       │       ├── __init__.py
│       │       ├── value_objects.py     # ProductHandle, DocHandle, EpicKey
│       │       └── config.py            # ProductFrameworkConfig dataclass
│       ├── application/
│       │   ├── __init__.py
│       │   ├── dtos.py
│       │   ├── services.py              # 24 existing services
│       │   └── framework_services.py    # NEW — 4 framework services + bootstrap orchestration
│       └── infrastructure/
│           ├── __init__.py
│           ├── http_client.py           # NEW — stdlib urllib base (replaces requests)
│           ├── jira_client.py           # MIGRATED — uses http_client
│           ├── confluence_client.py     # MIGRATED — uses http_client
│           ├── markdown_formatter.py    # COPIED VERBATIM
│           ├── yaml_codec.py            # NEW — pure-Python YAML
│           ├── env_loader.py            # NEW — stdlib .env parser (replaces dotenv)
│           ├── config.py                # MIGRATED — uses env_loader
│           ├── framework_config.py      # NEW — .docframework.yaml loader
│           └── (other existing files copied + adapted)
└── tests/
    ├── unit/                            # per-module unit tests
    └── integration/                     # smoke tests with HTTP fixtures
```

## 5. Strategy

### 5.1 Copy + adapt (not move)

For each Inovagio source artifact, we **copy** the file into the new repo at its new location, then adapt:

- Update import paths (`from .domain.value_objects` → `from atlassiancli.domain.value_objects`)
- Strip Inovagio-specific hardcoded values into config
- Replace 3rd-party imports with stdlib equivalents (see §5.2–§5.4)

**Inovagio retains its files unchanged.** Future Inovagio bridge-script invocations continue to work via the existing `scripts/atlassian_v3/` and `scripts/_docframework.py`.

### 5.2 Pure-Python YAML codec (replaces `_inovagio_yaml.py`)

The Inovagio bridge uses `scripts/_inovagio_yaml.py`, which is a `ctypes` wrapper around `libinovagio_yaml_c_abi.dylib` — built from Inovagio's C++ codebase. **The atlassiancli repo cannot depend on this**; it would force every consuming project to first build Inovagio.

Approach: write a **pure-Python YAML parser + writer** in `src/atlassiancli/infrastructure/yaml_codec.py`. Subset matches what the Inovagio C++ engine supports plus what doc-framework manifests use:

- Mappings (`key: value`)
- Block sequences (`- item`)
- Compact-mapping-in-sequence (`- key: val\n  key2: val2`)
- Flow-style sequences (`[A, B, C]`)
- Scalars: null / bool / int / float / string
- Single-quoted + double-quoted strings (with `\n \t \r \\ \"` escapes)
- Block literal scalars (`|` with `|-` strip and clip default)
- Comments (`#`, after whitespace, not inside quotes)
- Document separators (`---` / `...`) — ignored
- `${VAR:-default}` env expansion (optional, can be a flag)

NOT supported (none of our manifests use them):
- Anchors (`&name` / `*name`)
- Tags (`!!str`)
- Multi-doc
- Folded scalars (`>`)
- Flow-style mappings (`{key: val}`)

Estimated size: ~400-500 lines of Python.

The parser produces `dict / list / str / int / float / bool / None` directly — the same Python types `yaml.safe_load` returns. The writer emits canonical YAML matching what `yaml.safe_dump` produces (modulo `|-` vs `|` chomp convention noted in Inovagio PR #1053).

### 5.3 stdlib HTTP client (replaces `requests`)

Pattern: a small `HttpClient` class wrapping `urllib.request` with the methods atlassian_v3 actually uses (GET, POST, PUT, DELETE), JSON encode/decode helpers, and Basic auth via `Authorization` header (matches what `requests.auth.HTTPBasicAuth` does today).

The 6 files using `requests` get updated to use `HttpClient` instead:
- `infrastructure/jira_client.py`
- `infrastructure/confluence_client.py`
- `infrastructure/confluence_importer.py` (2 usages)
- `clear_description.py`
- (any others surfaced during migration)

Estimated size: ~150 lines.

### 5.4 stdlib `.env` parser (replaces `dotenv`)

`dotenv` parses `.env` files into `os.environ`. The semantics we need:

- `KEY=VALUE` lines
- `# comment` lines stripped
- Empty lines stripped
- `KEY="quoted value"` and `KEY='quoted value'` supported
- Variable expansion `${VAR}` (optional)

Estimated size: ~50 lines of Python.

### 5.5 Drop `cryptography` / `extract_keys.py`

The `cryptography` lib in Inovagio's `scripts/extract_keys.py` is for Ed25519 keypair generation. Not core to the Atlassian CLI. Two options:

**Option A:** Don't copy `extract_keys.py` to atlassiancli. It's unrelated — leave in Inovagio.

**Option B:** Copy it to atlassiancli but mark `cryptography` as an optional extra (`pip install atlassiancli[crypto]`).

**Default decision:** Option A. This is an Atlassian CLI, not a key-management tool.

## 6. Phased rollout (7 PRs)

Each PR is small + reviewable + lands a working subset. After all 7, atlassiancli is feature-complete, pip-installable, and zero-pip-dep.

### PR 1 — Bootstrap the package skeleton

**Files:**
- `pyproject.toml` (PEP 517/518, console entry `atlassiancli = "atlassiancli.cli.main:main"`, dev deps optional)
- `src/atlassiancli/__init__.py` (version)
- `src/atlassiancli/__main__.py` (delegates to `cli.main`)
- `src/atlassiancli/cli/main.py` (minimal — prints version, no subcommands yet)
- `.gitignore` (Python boilerplate)
- `tests/test_smoke.py` (import + version check)
- `README.md` (replace placeholder — install + quick start)

**Verification:** `pip install -e .` in a venv, then `atlassiancli --version` prints.

### PR 2 — stdlib infrastructure (no functionality yet)

**Files added:**
- `src/atlassiancli/infrastructure/http_client.py` — `HttpClient` class (GET/POST/PUT/DELETE, basic auth, JSON helpers)
- `src/atlassiancli/infrastructure/yaml_codec.py` — pure-Python YAML parser + writer
- `src/atlassiancli/infrastructure/env_loader.py` — `.env` file parser

**Tests:**
- `tests/unit/test_yaml_codec.py` — round-trip every manifest YAML construct (mappings, sequences, flow lists, block literals, comments, scalars)
- `tests/unit/test_http_client.py` — auth header, JSON encode/decode (no live network — use stdlib `unittest.mock`)
- `tests/unit/test_env_loader.py` — quoted values, comments, var expansion

**Verification:** all unit tests pass. No live API calls.

### PR 3 — Copy + adapt atlassian_v3 (no framework yet)

**Source:** `scripts/atlassian_v3/{domain,application,infrastructure,cli}/`

**Files added:**
- All 43 Python files from the source, copied to `src/atlassiancli/...` with import paths updated
- `infrastructure/jira_client.py` migrated to use `HttpClient`
- `infrastructure/confluence_client.py` migrated to use `HttpClient`
- `infrastructure/confluence_importer.py` migrated
- `infrastructure/markdown_formatter.py` copied verbatim
- `infrastructure/config.py` migrated to use `env_loader`
- `cli/main.py` extended to register the 24 existing subcommands
- `cli/composition_root.py` updated for new package paths

**What changes vs Inovagio:**
- Hardcoded `INOV` project key → reads from `.atlassiancli.yaml` config (or env var)
- Confluence space id `196612` → from config
- Hub page ids → from per-project config
- Composition root reads project config at startup

**Tests:**
- `tests/unit/test_jira_client.py` — uses `HttpClient` mock
- `tests/unit/test_confluence_client.py` — uses `HttpClient` mock
- Existing unit tests from atlassian_v3 (if any portable ones) brought along

**Verification:** all 24 existing subcommands invocable (with mocked HTTP); `atlassiancli --help` shows them.

### PR 4 — Add `framework` subcommand

**Source:** `scripts/_docframework.py` + the 4 bridge scripts in Inovagio.

**Files added:**
- `src/atlassiancli/domain/framework/value_objects.py` — `ProductHandle`, `DocHandle`, `EpicKey`, `StoryId`
- `src/atlassiancli/domain/framework/config.py` — `ProductFrameworkConfig` dataclass
- `src/atlassiancli/infrastructure/framework_config.py` — `.docframework.yaml` loader (uses `yaml_codec`)
- `src/atlassiancli/application/framework_services.py` — 4 services:
  - `CreateStoriesService`
  - `VerifyStoriesService`
  - `ReverseSyncService`
  - `SyncDocsService`
  - `BootstrapService` (orchestrates the runbook §3 procedure)
- `src/atlassiancli/cli/framework_handlers.py` — CLI handler routing `framework <verb>`
- `cli/main.py` extended to register `framework` subcommand

**Tests:**
- `tests/unit/test_framework_config.py` — load + validate `.docframework.yaml` fixtures
- `tests/unit/test_framework_services.py` — service-level tests with mocked Jira/Confluence clients
- `tests/integration/test_framework_create_stories.py` — round-trip a fixture manifest set against a recorded HTTP response set

**Verification:**
- `atlassiancli framework create-stories --product mnemos --dry-run` — locally tests against an example product config
- `atlassiancli framework --help` lists 5 subcommands

### PR 5 — Documentation

**Files added:**
- `README.md` — install, quick start, link to USAGE / RUNBOOK
- `docs/USAGE.md` — every subcommand with examples (full reference)
- `docs/RUNBOOK.md` — operational procedures (adapted from Inovagio's `INOVAGIO_DOC_FRAMEWORK_RUNBOOK.md`)
- `docs/ARCHITECTURE.md` — DDD layered architecture
- `docs/EXAMPLES/minimal-project/` — Jira-only starter (single project, no doc-framework)
- `docs/EXAMPLES/doc-framework-product/` — full doc-framework product (template + sample `.docframework.yaml`)

**Verification:** docs render cleanly on GitHub; example projects work when copied.

### PR 6 — CI + linting

**Files added:**
- `.github/workflows/ci.yml` — Python 3.10/3.11/3.12, lint (ruff or pyflakes), test, build wheel
- `.github/workflows/release.yml` — on tag, build + publish to PyPI (gated)
- `pyproject.toml` extended with `[tool.ruff]` config

**Verification:** CI passes on push.

### PR 7 — pip-installable polish

**Files added:**
- `MANIFEST.in` (if needed for example data)
- `pyproject.toml` extended with project metadata (description, classifiers, urls)
- `docs/INSTALL.md` — pip install instructions

**Verification:**
- `python -m build` produces a wheel
- `pip install dist/atlassiancli-X.Y.Z-py3-none-any.whl` in a fresh venv works
- `atlassiancli framework --help` runs

## 7. Self-containment criteria

When all 7 PRs land, atlassiancli must satisfy:

- [ ] **Zero pip deps at runtime.** `pip install atlassiancli` (eventually) installs nothing from PyPI except what's in stdlib.
- [ ] **No imports from Inovagio.** `grep -r "from inovagio\|import inovagio" src/` returns nothing.
- [ ] **No hardcoded Inovagio values.** `grep -r "INOV\|inovagio" src/` returns only generic strings (e.g. copyright headers), no semantic uses.
- [ ] **Copy-deployable.** `cp -R src/atlassiancli /target/project/` then `python -m atlassiancli framework --help` works.
- [ ] **Pip-installable.** `python -m build` produces a wheel; `pip install <wheel>` works in fresh venv.
- [ ] **Inovagio's bridge scripts unchanged.** `scripts/atlassian_v3/`, `scripts/_docframework.py`, and the 4 bridge scripts in Inovagio still work as before — operators have a choice of running directly via Inovagio's scripts OR via `atlassiancli`.

## 8. Open questions for the operator

Before PR 1 lands, please confirm:

1. **Repo layout — `src/` or flat?** I propose `src/` (PEP 518 best practice). Alternative is flat (everything at repo root). `src/` is recommended for pip-installable packages.
2. **Console entry-point name.** I propose `atlassiancli`. Alternatives: `atl`, `axc`, `atlasciii`. Once published to PyPI, this becomes the user's everyday command.
3. **Python version floor.** I propose 3.10 (matches Inovagio's). Alternatives: 3.9 (broader compat) or 3.11 (use modern features).
4. **Test framework.** I propose `unittest` (stdlib). Alternative: `pytest` (3rd-party but ubiquitous). Per the no-pip-dep rule, `unittest` is the natural choice.
5. **Lint tool.** Recommendation: `ruff` (single binary, very fast) — but it's a dev-time tool, not a runtime dep, so it doesn't violate the no-pip-dep rule. Still your call.
6. **Versioning.** I propose `0.1.0` for PR 1, semver from there. Alternative: calver.
7. **License.** Already MIT in the repo. Confirming this stays.
8. **Confluence / Jira API tokens at runtime.** Continue using `ATLASSIAN_EMAIL` + `ATLASSIAN_TOKEN` env vars, with `.env` file fallback?

## 9. Future enhancements (post-PR-7, optional)

- **Profile system.** `atlassiancli --profile inovagio framework verify-stories` — per-profile auth + project mapping in `~/.atlassiancli/profiles.yaml`.
- **MCP integration.** Bridge atlassiancli to Anthropic's MCP for use as a Claude tool.
- **Plugin architecture.** Third parties write subcommands as separate packages discovered via entry points.
- **Replace `dotenv` even more cleanly** with `tomllib`-style config (Python 3.11+ stdlib).
- **Optional cryptography dep** if `extract_keys.py` is requested as a feature.
