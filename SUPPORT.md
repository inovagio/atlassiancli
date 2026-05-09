# Getting support

Thanks for using `atlassiancli`. Here's how to get help, and where each kind of question goes.

## Quick triage

| You want to... | Use this channel |
|---|---|
| Report a reproducible bug | Open a [Bug report](https://github.com/inovagio/atlassiancli/issues/new?template=bug_report.yml) issue. |
| Request a new feature | Open a [Feature request](https://github.com/inovagio/atlassiancli/issues/new?template=feature_request.yml) issue. |
| Ask a usage question | Start a thread in [Discussions](https://github.com/inovagio/atlassiancli/discussions). |
| Report a security issue | **Email `brian@inovagio.com`** — see [SECURITY.md](SECURITY.md). |
| Contribute code | Read [CONTRIBUTING.md](CONTRIBUTING.md) and open a PR. |

## Before you open an issue

1. **Run the latest version.** `pip install --upgrade inovagio-atlassian` and confirm the bug still reproduces.
2. **Check existing issues.** Search both open and closed issues for the same symptom.
3. **Capture the inputs.** Issues without a reproduction get closed quickly because there's nothing to act on.

## What you can expect

`atlassiancli` is maintained best-effort. Bug reports with a clean repro typically get triaged within a few working days. Feature requests are evaluated against the project scope (a Python CLI for Atlassian Cloud, no server install, no third-party paid services). PRs that fit the scope and ship with tests get reviewed faster than ideas alone.

There is **no commercial SLA** behind this project. Production users should plan for that.

## What's out of scope

- Issues with the Atlassian APIs themselves — file with Atlassian.
- Self-hosted Jira/Confluence Server / Data Center — `atlassiancli` targets Cloud only.
- Custom workflow automation that would require shipping additional commands per request — fork the CLI or build on top of it.
