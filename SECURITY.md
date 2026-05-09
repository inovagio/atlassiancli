# Security policy

## Supported versions

`atlassiancli` follows semantic versioning. Security fixes target the latest released minor version. Older versions are not patched.

| Version | Supported |
|---|---|
| Latest minor | ✅ |
| Anything older | ❌ |

## Reporting a vulnerability

**Please do not open a public GitHub issue for security problems.**

Email `brian@inovagio.com` with:

- A concise description of the issue.
- A reproduction (commands / inputs / expected vs actual behavior).
- The version of `atlassiancli` you tested against (`atlassiancli --version`).
- Whether you have already disclosed the issue to anyone else.

You should expect:

- An acknowledgement within **3 working days**.
- A triage decision within **10 working days** (accepted / not-applicable / needs-more-info).
- A fix or mitigation timeline communicated alongside the triage decision.

If the issue is accepted, we'll credit you in the release notes unless you ask us not to.

## Out of scope

The following are *not* considered vulnerabilities in `atlassiancli`:

- Misconfiguration of the user's Atlassian account (incorrect API token scopes, unintended PAT permissions, etc.).
- Issues caused by user-supplied API tokens being committed to source control or leaked through other means.
- Bugs in the upstream Atlassian REST APIs or in third-party libraries (please report those to the relevant project).
- Denial of service against the user's own machine when handing the CLI deliberately malformed inputs.

## Token handling guidance

`atlassiancli` reads credentials from environment variables (`ATLASSIAN_EMAIL`, `ATLASSIAN_TOKEN`) or a per-profile TOML file under `~/.atlassiancli/`. We strongly recommend:

- Issue Atlassian API tokens with the **minimum scope** required for your workflow.
- Rotate tokens at least every 90 days.
- Never commit tokens, `.env` files, or `~/.atlassiancli/*.toml` to source control.
- Use a separate token per machine / per CI environment so you can revoke without taking everything down.

If you believe a token has been leaked, revoke it immediately at https://id.atlassian.com/manage-profile/security/api-tokens before reporting the leak.
