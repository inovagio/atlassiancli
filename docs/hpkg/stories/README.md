# Hpkg — Stories

Stories live as YAML manifests under [`manifests/`](manifests/) and ship to Jira via `atlassiancli framework create-stories --product hpkg`. The manifest is the source of truth — Jira mirrors it.

## Authoring flow

1. Pick the next story id (e.g. `S2.3` for the 3rd story under epic E-02).
2. Copy [`manifests/S1.1-example.yaml`](manifests/S1.1-example.yaml) to `manifests/S<X.Y>-<slug>.yaml`.
3. Fill in goal, acceptance criteria, dependencies, definition of done.
4. Run `atlassiancli framework create-stories --product hpkg` to push to Jira.
5. When the story closes, log evidence at [`../evidence/S<X.Y>.md`](../evidence/).
