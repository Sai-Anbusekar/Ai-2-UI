---
description: Show the progress of an Amber AI 2 UI run (shared phases, per-platform targets, gates, features, documents)
argument-hint: "[output folder containing .html2app/state.json]"
---

Read `.html2app/state.json` (in `$ARGUMENTS` if given, otherwise search the current directory up
to depth 3). Do not change anything. Report:

- Configuration: targets (platform + architecture each), user-story mode, tests, API mode, new/existing project, downloads, gate mode
- A table of the shared phases (intake, visual analysis, requirements, delivery) with their status
- Per target: a row with project setup / implementation / tests / visual validation status, and features built / total with the remaining names
  (a version 1 state file without `targets` is one `ios-swiftui` target)
- Which deliverable documents exist under `Documentation/` (with links) and which are missing
- The next action (for example "Gate B is waiting for your approval. Run /amber-ai-2-ui:resume")
