---
description: Resume an Amber AI 2 UI run from its saved state (after a break, a context reset or a gate)
argument-hint: "[output folder containing .html2app/state.json]"
---

# Resume an Amber AI 2 UI run

Arguments: `$ARGUMENTS`

1. Find the state file: `$ARGUMENTS/.html2app/state.json` if a folder was given. Otherwise search the
   current directory (max depth 3) for `.html2app/state.json`. If several are found, ask which one
   with `AskUserQuestion`. If none is found, tell the user and suggest `/amber-ai-2-ui:start`.
2. Read the state and check it against the disk: documents, screenshots and source files that a `done`
   phase claims to have produced must exist. A phase whose outputs are missing goes back to `pending`.
3. Tell the user in 3–5 lines where the run stands: done phases, current phase, pending gate, features
   built vs remaining.
4. If a gate is `awaiting_approval`, ask that gate's question again (see `/amber-ai-2-ui:start`).
5. Otherwise continue from the first phase that is not `done`/`approved`/`skipped`, following the
   instructions in the `start` command exactly (same rules, gates, subagents and skills). Re-read
   `plugin_root` from the state; if the path no longer exists, locate the plugin again as described there.
6. Multi-platform runs: continue the first target in `state.targets` whose phases are not all done. A version 1 state file (no `targets`) is a single `ios-swiftui` target.
