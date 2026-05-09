# Example: agent-driven-workflow

Sample wiring for an autonomous AI coding agent that drives ticket-to-PR
cycles using atlassiancli as its Atlassian back-end.

## What this example shows

- A **project-agnostic agent prompt template** illustrating how to
  describe atlassiancli to an LLM-driven agent (so the agent knows
  which subcommands to call, how to parse `--json` output, and how to
  branch on exit codes).
- An **annotated invocation transcript** of one full
  ticket-to-PR cycle, showing the exact CLI calls and JSON envelopes
  the agent's state machine processes.

This example is purely illustrative — there is no runtime here. Use it as
a starting point when you write your own agent prompt and wiring code in
your project.

## How to use

1. Read [sample-agent-prompt.md](sample-agent-prompt.md) end-to-end.
   Understand the phase model: fetch → validate → mark in-progress →
   implement → mark done.
2. Adapt the prompt for your project: replace `<PROJECT-KEY>`,
   `<BOARD-ID>`, and any project-specific instructions.
3. Read [sample-invocation-transcript.txt](sample-invocation-transcript.txt)
   to see exactly which CLI calls the prompt expects to make.
4. Wire those same calls into your agent runtime using the Python
   reference snippet in
   [docs/AGENT_INTEGRATION.md §6](../../AGENT_INTEGRATION.md).

## Files

- `sample-agent-prompt.md` — markdown prompt template (project-agnostic)
- `sample-invocation-transcript.txt` — annotated transcript of one cycle

## Reference

The CLI contract this prompt depends on is fully specified in
[docs/AGENT_INTEGRATION.md](../../AGENT_INTEGRATION.md):

- §2 — JSON envelope schema
- §3 — exit-code contract
- §4 — idempotency guarantees
- §5 — recommended invocation patterns
