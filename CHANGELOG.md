# Changelog

All notable changes to atlassiancli are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
