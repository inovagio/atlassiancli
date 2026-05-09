# atlassiancli — Examples

Three runnable example layouts illustrating the supported shapes a consuming
project can take.

| Example | When to use |
|---|---|
| [minimal-project/](minimal-project/) | You only want Jira / Confluence basics — no doc-framework bridge. Single `.atlassiancli.yaml` + `.env`. |
| [doc-framework-product/](doc-framework-product/) | You want the full per-product YAML-manifest framework (`docs/<product>/`) wired to Jira + Confluence. |
| [agent-driven-workflow/](agent-driven-workflow/) | You're wiring atlassiancli into an autonomous AI coding agent that drives ticket-to-PR cycles. |

Copy the directory you want into your project root, replace placeholders
(`<PROJECT-KEY>`, `<HUB-PAGE-ID>`, etc.), and run `atlassiancli --help` from
that root.

Every example is **project-agnostic** — the placeholders are the only thing
you need to replace. Nothing in these examples assumes a specific
organisation, project, or Atlassian site.

## Placeholder convention

Across all examples:

- `<PROJECT-KEY>` — your Jira project key (e.g. `PROJ`)
- `<SPACE-KEY>` — your Confluence space key (e.g. `PROJ`)
- `<HUB-PAGE-ID>` — the Confluence page id you'll use as the product hub
- `<your-site>` — your Atlassian site subdomain (`<your-site>.atlassian.net`)
- `<your-email>` — your Atlassian account email
- `<api-token>` — an API token from <https://id.atlassian.com/manage-profile/security/api-tokens>
- `<PRODUCT-HANDLE>` — the directory name + `product.id` for a doc-framework product
- `<EPIC-KEY>` — a Jira epic issue key

Every placeholder is wrapped in `<...>` so a `grep` will surface anything
you missed before running the CLI.
