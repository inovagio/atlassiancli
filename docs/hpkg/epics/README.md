# Hpkg — Epics

Epic docs are the unit at which we plan and review. Each gets a numbered file (`E-01-...md`, `E-02-...md`) and one corresponding Jira epic.

## Index

| ID | Title | Jira | Status |
|---|---|---|---|
| E-01 | _<title>_ | _<JIRA-KEY>_ | Draft |

## Authoring an epic

1. Copy [`E-01-example-epic.md`](E-01-example-epic.md) to `E-NN-<short-title>.md`.
2. Fill in Goal / Stories / Gates.
3. Create the corresponding Jira epic; record its key in [`../.docframework.yaml`](../.docframework.yaml) under `jira.epics`.
4. Author story manifests under [`../stories/manifests/`](../stories/manifests/).
5. Run `atlassiancli framework create-stories --product hpkg` to push them to Jira.
