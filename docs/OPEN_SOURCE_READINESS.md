# Open-source readiness (best-practice assessment)

This checklist aligns `inovagio/atlassiancli` with common settings and guardrails used by mature public OSS repositories on GitHub.

## Current baseline (from repository contents)

### Present
- `README.md`
- `LICENSE` (MIT)
- `CONTRIBUTING.md`
- CI workflow (`.github/workflows/ci.yml`)
- Release workflow (`.github/workflows/release.yml`)
- Dependabot config (`.github/dependabot.yml`)

### Missing
- `SECURITY.md`
- `CODE_OF_CONDUCT.md`
- Issue templates (`.github/ISSUE_TEMPLATE/*`)
- Pull request template (`.github/pull_request_template.md`)

## Recommended GitHub repository settings

Enable these before or while making the repository public:

1. **General**
   - Enable **Allow forking**
   - Enable **Automatically delete head branches**
   - Keep default branch as `main`

2. **Branch protection for `main`**
   - Require pull requests before merge
   - Require approvals
   - Require status checks to pass (CI workflow checks)
   - Require branch to be up to date before merge
   - Require conversation resolution before merge
   - Block force pushes and branch deletion
   - Optionally require signed commits

3. **Security posture**
   - Enable Dependency graph
   - Enable Dependabot alerts + security updates
   - Enable Secret scanning + push protection
   - Enable Code scanning (CodeQL), if available on plan
   - Restrict Actions to trusted actions/owners where possible

4. **Release hygiene**
   - Protect release workflow environments (`test-pypi`, `pypi`) with reviewers
   - Limit which branches/tags can deploy to publish environments
   - Ensure trusted publishing is configured intentionally
   - Keep changelog and semver/tag process consistent

## Community health target state

For a credible public OSS baseline, include:
- `SECURITY.md` (private vulnerability reporting policy and SLA)
- `CODE_OF_CONDUCT.md` (Contributor Covenant or org policy)
- Issue templates (bug report, feature request)
- PR template (checklist: tests, docs, risk, rollout)

Optional but often useful:
- `SUPPORT.md` (triage/support scope)
- GitHub Discussions (if you want Q&A separate from issues)

## Pre-publication launch order

1. Secret and history audit (code, Actions logs, org/repo secrets)
2. Add missing community health files
3. Configure branch protection and required checks
4. Enable security features (alerts/scanning/push protection)
5. Verify release environment protections
6. Enable forking + auto-delete branches
7. Switch repository visibility to public
