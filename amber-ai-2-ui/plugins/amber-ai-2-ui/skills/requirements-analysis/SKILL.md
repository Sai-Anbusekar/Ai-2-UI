---
name: requirements-analysis
description: Phase 2 of amber-ai-2-ui. Turns the Phase 1 HTML analysis into the three key documents, namely UI/UX gap analysis (missing or confusing flows), API analysis (non-working APIs and UI-field-to-API mapping when API docs exist; a proposed API specification plus mock data when they do not), and user stories with acceptance criteria (generated, validated or gap-filled). Use after the screen inventory is approved and before implementation.
---

# Requirements analysis

Three documents, written by three subagents in parallel, each from the same evidence:
`<out>/Documentation/{Screen_Inventory,Navigation_Flow,Screen_Specifications,Design_System,Asset_Mapping}.md`,
the screenshots, and the user's uploads (API docs, user stories) recorded in `state.json`.

| Document | Subagent | Template |
|---|---|---|
| `UI_UX_Gap_Analysis.md` | `ux-gap-analyst` | `references/ui-ux-gap-template.md` |
| `API_Analysis_Report.md` (docs uploaded) | `api-analyst` | `references/api-report-template.md` |
| `Proposed_API_Specification.md` + `proposed_api.openapi.json` (no docs) | `api-analyst` | `references/proposed-api-template.md` |
| `User_Stories.md` | `user-story-writer` | `references/user-stories-template.md` |

## Rules shared by all three

- **Evidence or assumption.** Every finding cites a screen ID, screenshot or interaction-log row.
  Anything not observed is marked `Assumption:` and also listed under "Open questions".
- **HTML cannot tell you everything.** It shows appearance, click behaviour and destinations. It does
  not show business validation, approval rules, error handling for failed APIs, limits or
  permissions. Do not invent those rules. Raise them as questions with a suggested default.
- **Static vs dynamic.** Static copy (titles, button labels, helper text) never needs an API.
  Dynamic values (names, balances, lists, dates, statuses, counts, images of user content, selected
  options) need a data source. Use the "Dynamic data fields" tables in `Screen_Specifications.md`.
- **Severity** for gaps and API issues: `Blocker` (cannot implement or ship the flow correctly),
  `Major` (works, but users get stuck, confused or see wrong data), `Minor` (polish or consistency).
- Write tables, not essays. One row per finding, with an ID (`UX-01`, `API-07`, `US-12`), so the
  findings can be tracked into tickets.

## Document 1 — UI/UX gaps (`ux-gap-analyst`)

Look for, at least:
- **Missing flows**: dead-end buttons, screens with no way back, missing forgot-password / sign-up /
  logout / edit / delete / cancel paths, missing confirmation before destructive or financial
  actions, missing success screens, onboarding that cannot be skipped or revisited.
- **Missing states**: loading, empty, error, offline, no-permission, partial data, very long text,
  zero/large numbers, first-time vs returning user.
- **Confusing flows**: inconsistent back behaviour, same action with different labels, different
  actions with the same label, unclear primary action, hidden gestures, modal stacking, unexpected
  navigation destinations, required fields not marked, validation only after submit.
- **Inconsistencies**: components or colours that differ for the same purpose, spacing/typography
  drift, icon styles mixed.
- **Platform fit**: patterns that clash with iOS conventions (Android-style back arrows,
  hamburger-only navigation, tiny tap targets under 44×44 pt, missing safe-area handling, no Dynamic Type room).
- **Accessibility**: contrast below WCAG AA (compute it from measured colours), icon buttons without
  labels, colour-only status.
- If user stories were provided: story ↔ screen coverage (stories with no screen, screens with no story).

Each gap gets a recommendation and a decision note on what the native app will do meanwhile
(for example "implement as in HTML", or "add a standard iOS alert, pending confirmation").

## Document 2 — API (`api-analyst`)

### A. API documents uploaded

1. **Inventory**: `python3 -I <plugin_root>/scripts/probe_api.py --spec <file> --out <out>/Documentation/api_probe`.
   For PDF/Markdown/Word docs, read them and build the same inventory by hand (method, path, params,
   body, response fields, auth).
2. **Live check** (only if intake chose it): add `--live --base-url <url> --header-env <VAR>`, plus
   `--params` with path values. `--allow-write` only if intake chose "Full testing" and the base URL
   is a test/staging server. Results: `api_probe_results.md`.
   - "Not working" means observed: connection failure, 5xx, unexpected 4xx with valid input, invalid
     JSON, or a response that does not match the documented schema.
   - Endpoints that were not called are **"Not verified"**, never "working".
   - Without live testing, the report says clearly that no endpoint was executed, and limits itself
     to documentation issues: missing schemas, inconsistent types, missing error models, missing pagination, undocumented auth.
3. **Screen ↔ endpoint map**: which calls each screen needs, in which order (dependency sequence: login → token → profile → accounts).
4. **UI field ↔ API field mapping** for every **dynamic** field (exclude static text):
   UI screen · UI field · API endpoint · response path · type (UI vs API) · transform (format,
   currency, date) · status `Mapped` / `Missing in API` / `Type mismatch` / `Ambiguous` / `Extra (unused)`.
   Missing request parameters (the UI collects something the API does not accept, or the API needs
   something the UI never collects) are issues too.
5. **Issues and recommendations**, with severity.

### B. No API documents (mock mode)

Design the API the UI needs, labelled **"Proposed API Specification. Not an existing backend."**
For every endpoint: purpose, screens, method, path, headers (auth), path/query params, request body
(JSON schema and example), success response (schema and example), error responses (400/401/403/404/409/422/500
with a shared error model), pagination, idempotency for payments/submissions, and the UI-field mapping.
Also write:
- `proposed_api.openapi.json`: OpenAPI 3.0 of the same endpoints (valid JSON).
- Mock payloads for each endpoint and scenario (success, empty, error) in
  `<out>/HTML_Analysis/MockData/<endpoint_name>[__scenario].json`. Values come from the design's
  sample content, so the mock app looks like the HTML. Phase 3 copies them into the app.

## Document 3 — User stories (`user-story-writer`)

Mode from `state.inputs.user_stories.mode`:
- `generate`: epics → stories for every screen and flow in the navigation diagram, including error
  and empty flows. Format: *As a <role>, I want <goal>, so that <benefit>*, with preconditions,
  acceptance criteria in Given/When/Then (positive and negative), navigation expectations, linked
  screens and API endpoints, priority (MoSCoW), and open questions.
- `provided`: do not rewrite the user's stories. Produce a validation report: story ↔ screen mapping,
  stories the UI does not support, UI behaviour no story covers, acceptance-criteria gaps, conflicts.
  Store a normalised copy (same IDs) for the test engineer.
- `partial`: both. Keep the user's stories as they are, then add generated stories for uncovered
  screens with IDs marked `(generated)`.

Acceptance criteria must be testable. They become the UI test cases in Phase 5.

## Orchestrator cross-check before Gate B

- Every screen in the inventory appears in at least one story.
- Every dynamic field appears in the API mapping (or the proposed spec).
- Every `Blocker` gap and every `Assumption` is listed in the documents' "Open questions" sections.
- Collect all open questions into one list for the user, in priority order.
