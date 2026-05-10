# Changelog

All notable changes to atlassiancli are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.6.1](https://github.com/inovagio/atlassiancli/compare/v0.6.0...v0.6.1) (2026-05-10)


### Documentation

* frame CLI before DevCycle in README intro ([#51](https://github.com/inovagio/atlassiancli/issues/51)) ([b5235dd](https://github.com/inovagio/atlassiancli/commit/b5235dd534d9aa4ceee72a6fe25059a5ebec2381))

## [0.6.0](https://github.com/inovagio/atlassiancli/compare/v0.5.0...v0.6.0) (2026-05-10)


### Features

* framework adopt for projects with existing prose docs ([#49](https://github.com/inovagio/atlassiancli/issues/49)) ([ea26f8c](https://github.com/inovagio/atlassiancli/commit/ea26f8c4f65a774d21432e654b0d167c53e88fbb))

## [0.5.0](https://github.com/inovagio/atlassiancli/compare/v0.4.0...v0.5.0) (2026-05-10)


### Features

* collision prompt + --non-interactive / -y (v0.4.1) ([#47](https://github.com/inovagio/atlassiancli/issues/47)) ([44a5806](https://github.com/inovagio/atlassiancli/commit/44a5806ac77b72316365ef7336cad9f27954158b))

## [0.4.0](https://github.com/inovagio/atlassiancli/compare/v0.3.0...v0.4.0) (2026-05-10)


### Features

* framework analyze-agent-instructions (v0.4.0) ([#44](https://github.com/inovagio/atlassiancli/issues/44)) ([208ea52](https://github.com/inovagio/atlassiancli/commit/208ea52385068451ec1585b0999f6b6a5462d13b))

## [0.3.0](https://github.com/inovagio/atlassiancli/compare/v0.2.1...v0.3.0) (2026-05-10)


### Features

* bootstrap infers --product on single-product repos (v0.3.0) ([#42](https://github.com/inovagio/atlassiancli/issues/42)) ([886c72c](https://github.com/inovagio/atlassiancli/commit/886c72c31d6bba16ebea7d1d0fd8b711f50633ba))

## [0.2.1](https://github.com/inovagio/atlassiancli/compare/v0.2.0...v0.2.1) (2026-05-10)


### Bug Fixes

* align next_steps with kit's [@devcycle](https://github.com/devcycle) invocation (v0.2.1) ([#40](https://github.com/inovagio/atlassiancli/issues/40)) ([6b704fb](https://github.com/inovagio/atlassiancli/commit/6b704fbb5496b15cd9bcfeefb97adf1a93bd5dd7))

## [0.2.0](https://github.com/inovagio/atlassiancli/compare/v0.1.4...v0.2.0) (2026-05-10)


### Features

* framework install-agent — deploy autonomous-dev kit (v0.1.5) ([#38](https://github.com/inovagio/atlassiancli/issues/38)) ([7a868bf](https://github.com/inovagio/atlassiancli/commit/7a868bf8377656dcb41b0a1e49de7470154d2c3a))

## [0.1.4](https://github.com/inovagio/atlassiancli/compare/v0.1.3...v0.1.4) (2026-05-10)


### Bug Fixes

* ship templates inside the wheel (v0.1.4) ([#36](https://github.com/inovagio/atlassiancli/issues/36)) ([ac0676a](https://github.com/inovagio/atlassiancli/commit/ac0676af0c821b8b685d35d74870ef1e79a89f6c))

## [0.1.3](https://github.com/inovagio/atlassiancli/compare/v0.1.2...v0.1.3) (2026-05-09)


### Bug Fixes

* **docs:** drop stale hardcoded v0.1.0 from README ([#34](https://github.com/inovagio/atlassiancli/issues/34)) ([44c612f](https://github.com/inovagio/atlassiancli/commit/44c612f6af3b168a64d3b68d5c4ecc2665e47499))

## [0.1.2](https://github.com/inovagio/atlassiancli/compare/v0.1.1...v0.1.2) (2026-05-09)


### Bug Fixes

* **version:** read __version__ from package metadata ([#32](https://github.com/inovagio/atlassiancli/issues/32)) ([f6e06b4](https://github.com/inovagio/atlassiancli/commit/f6e06b4c8fe2cf579a0b89a66691e53bd672af7a))

## [0.1.1](https://github.com/inovagio/atlassiancli/compare/v0.1.0...v0.1.1) (2026-05-09)


### Documentation

* reframe — DevCycle is the system; CLI is one of three components ([#29](https://github.com/inovagio/atlassiancli/issues/29)) ([fe22182](https://github.com/inovagio/atlassiancli/commit/fe22182c786b7d89fd7badcb9cfb9854f21d4565))
* reframe as autonomous AI-agent development system ([#28](https://github.com/inovagio/atlassiancli/issues/28)) ([da644cb](https://github.com/inovagio/atlassiancli/commit/da644cb95c829c6b7452717f0af00d80eead9a47))

## [Unreleased]

### Changed
- **PyPI distribution name renamed from `atlassiancli` to `inovagio-atlassian`.** The `atlassian-cli` name on PyPI is taken and PyPI's normalizer treats `atlassiancli` as the same canonical name, so the package publishes under the org-prefixed form. The installed binary command stays `atlassiancli` and the importable Python module stays `atlassiancli` — only the `pip install` line changes.
  - Old (never actually published): `pip install atlassiancli`
  - New: `pip install inovagio-atlassian`
- OSS governance + supply-chain hardening: SECURITY.md / CODE_OF_CONDUCT.md / CODEOWNERS / SUPPORT.md, issue + PR templates, SHA-pinned actions in CI/release, least-privilege workflow permissions, deployment environments (`pypi` with required reviewer, `test-pypi` tag-only), CodeQL default setup, secret scanning + push protection, Dependabot security updates.
- CI runner unified on pytest (drops broken `unittest discover` step that was hidden by Actions being disabled at the org).

### Added
- Stack-aware SOP autogeneration: `framework bootstrap --auto-sops` (default ON) detects Python / TypeScript / Go / Rust / C++ / Java / Kotlin / C# / Ruby / JavaScript and emits SOPs tuned to the toolchain. New `framework regenerate-sops` command.
- `atlassiancli review <KEY>` — unified story-time gate composing `analyze ready` + `analyze sop` + `analyze architecture` with worst-of verdict.
- Multi-tenant profiles via `~/.atlassiancli/<profile>.toml` and an interactive `configure` wizard.

## [0.1.0] - 2026-05-09

### Added
- Initial release: standalone, zero-pip-dep Python 3.12+ CLI
- 24+ Atlassian basics subcommands (create / analyze / transition / sprint / report / docs / etc.)
- Agent-callable layer: `--json` output, exit-code contract (0 / 1 / 75 / 77), idempotency guarantees
- Story analysis tier: `analyze lint`, `analyze atomicity`, `analyze ready`, `enhance`, `template`
- Doc framework bridge: `framework {create-stories,verify-stories,reverse-sync,sync-docs,bootstrap}`
- Pure-Python YAML codec, stdlib HTTP client, stdlib `.env` loader
- Markdown to Confluence storage XHTML formatter
- DDD-layered architecture (domain / application / infrastructure / cli)
- CI workflows (push + PR), release workflow (tag-triggered, manual approval to PyPI)
- Examples: minimal-project, doc-framework-product, agent-driven-workflow

[Unreleased]: https://github.com/inovagio/atlassiancli/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/inovagio/atlassiancli/releases/tag/v0.1.0
