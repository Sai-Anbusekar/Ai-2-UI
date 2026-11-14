# Amber AI 2 UI — Claude Code plugin

Turns an **HTML mobile design** into **complete mobile apps** for the platforms you choose, in the
architecture you choose, and writes the documents a team needs around them.

```
/amber-ai-2-ui:start ./designs/banking-app.zip
```

## Platforms

Pick at most one option per section, and at least one section overall. Several sections can be combined in one run.

| Section | Options | Architectures |
|---|---|---|
| **Native iOS** | SwiftUI · UIKit | MVVM · MVVM-C · VIPER · Clean Architecture + MVVM |
| **Native Android** | Jetpack Compose (Kotlin) · KMP (Compose Multiplatform: Android + iOS) | MVVM · MVI · Clean Architecture + MVVM |
| **Cross-platform** | Flutter · React Native (TypeScript) | Flutter: BLoC · Riverpod · Provider (MVVM) · Clean + BLoC. React Native: Redux Toolkit · Zustand · MVVM (hooks) · Clean |

The HTML analysis and the three documents are produced once and shared. Each selected app is then set up,
built, tested and visually checked in turn, in `Application/<platform>/`.

**Template status:**
- **SwiftUI:** compile- and test-verified.
- **UIKit, Android Compose and KMP:** the project generators were run and checked.
- **Flutter:** the code passes `dart analyze`.
- **React Native:** three of the four architectures pass `tsc` and Jest.
- **Compiling the app code:** for every platform except SwiftUI, the first project build in Phase 3 is the first time it is compiled. Fixes are logged in `Documentation/<platform>/Template_Fixes.md`.

## What you provide

| # | Input | Options |
|---|---|---|
| 1 | HTML design (required) | `.html` file, folder, or `.zip` of the whole prototype |
| 2 | Platforms | the three sections above |
| 3 | Architecture | one per selected platform |
| 4 | User stories | I have them (validate) · Generate from the design · I have some (fill gaps) |
| 5 | Tests | Unit + UI · Unit only · UI only · None |
| 6 | API documentation | OpenAPI/Swagger, Postman, PDF, Markdown, **or none → mock data** |
| + | Project | New projects · Add to existing project(s) |
| + | Gates | Pause after each phase (recommended) · Run end to end |
| + | Downloads | Allow dependency downloads when building · Ask each time (Android, KMP, Flutter, RN) |

## What you get

```
GeneratedMobileApp/
├── Application/
│   ├── ios-swiftui/ · ios-uikit/ · android-compose/ · android-kmp/ · flutter/ · react-native/
├── HTML_Analysis/                  screenshots of every screen/state, measurements, assets, mock data
├── Documentation/
│   ├── UI_UX_Gap_Analysis.md       ① missing and confusing flows, missing states, a11y, platform fit
│   ├── API_Analysis_Report.md      ② with API docs: non-working APIs + UI-field ↔ API-field mapping
│   ├── Proposed_API_Specification.md + proposed_api.openapi.json   ② without API docs
│   ├── User_Stories.md             ③ generated or validated stories with acceptance criteria
│   ├── Screen_Inventory.md  Navigation_Flow.md  Design_System.md  Asset_Mapping.md  Screen_Specifications.md
│   └── <platform>/  Test_Cases.md · Test_Report.md · Visual_Comparison.md · Template_Fixes.md
├── .html2app/state.json            run state (resume with /amber-ai-2-ui:resume)
└── README.md
```

## How it works

| Phase | What happens | Done by | Gate |
|---|---|---|---|
| 0 Intake | Platforms, architectures and inputs; tool checks per platform | `project-intake` skill | confirm configuration |
| 1 Visual analysis | Explore every screen and state in a real browser; screenshots, measurements, assets, navigation flow, design system | `html-visual-analyst` | **A**: inventory complete? |
| 2 Requirements | UX gaps · API analysis or proposed API + mocks · user stories (in parallel) | `ux-gap-analyst`, `api-analyst`, `user-story-writer` | **B**: approve, answer questions |
| 3 Setup *(per platform)* | Generate the project, scaffold the architecture, import assets and fonts, first build | `native-implementation` skill | — |
| 4 Implementation *(per platform)* | Foundation, then features in parallel batches, then integration | `feature-builder` agents | — |
| 5 Tests *(per platform)* | Tests from the acceptance criteria, run on simulator/emulator | `test-engineer` | — |
| 6 Visual QA *(per platform)* | App screenshots vs HTML screenshots; fix; repeat up to 3 rounds | `visual-qa-reviewer` | — |
| 7 Delivery | README, deliverables checklist, summary | orchestrator | final review |

## Commands

| Command | Purpose |
|---|---|
| `/amber-ai-2-ui:start [design] [--api doc] [--stories file] [--project path] [--out dir]` | Start a run |
| `/amber-ai-2-ui:resume [out dir]` | Continue after a gate, a break or a context reset |
| `/amber-ai-2-ui:status [out dir]` | Show phase, platform, gate and deliverable status |

## Requirements

- **Always:** Claude Code; Python 3; Google Chrome (no-download browser inspection) or Node.js/npx (Playwright).
- **iOS (SwiftUI, UIKit), and the iOS side of KMP, Flutter and React Native:** macOS with Xcode 16 or newer and an iPhone simulator.
- **Android, KMP:** JDK 17, Android SDK (compileSdk 36), an emulator (AVD). Gradle downloads its distribution and libraries on the first build.
- **Flutter:** Flutter SDK (stable). **React Native:** Node.js 18+, CocoaPods, Maestro for e2e.
- **Disk space:** keep 10 GB or more free when building Android, KMP, Flutter or React Native apps.

## Helper scripts (`scripts/`)

| Script | Purpose |
|---|---|
| `analyze_html_source.py` | Static pre-pass: entry points, candidate screens, JS navigation calls, asset extraction, CSS token candidates |
| `chrome_cdp.py` | No-download browser driver using the installed Chrome/Edge/Brave (click, type, scroll, screenshots, scripts) |
| `browser/measure_screen.js`, `browser/list_interactives.js` | In-page measurement and clickable-element inventory |
| `create_xcode_project.py` | New Xcode project, `--ui swiftui\|uikit`, unit/UI test targets, `--info-key` for permission texts |
| `scaffold_architecture.py`, `import_assets.py`, `font_names.py` | iOS folder layout, asset catalog import, font PostScript names |
| `platforms/android-compose/create_project.py`, `svg_to_vector.py`, `capture_screens.py` | Gradle project, SVG → VectorDrawable, emulator screenshots |
| `platforms/android-kmp/create_project.py` | Compose Multiplatform project with the iOS wrapper Xcode project |
| `platforms/flutter/create_project.py` | `flutter create` + architecture overlay, screenshot tour driver |
| `platforms/react-native/create_project.py`, `gen_mock_index.py` | React Native overlay on the CLI template, mock-data index |
| `probe_api.py` | API inventory from OpenAPI/Postman; optional live checks (GET by default) |
| `capture_sim_screens.py` | iOS simulator screenshots per route plus a side-by-side comparison page |

## Safety

- API secrets are passed only through environment variables or local files you set up. They are never written to reports.
- Only GET requests go to a real API unless you approve full testing against a test/staging server.
- Dependency and font downloads follow your intake answer. Existing projects are never restructured.

## Changelog

**2.0.0: Amber AI 2 UI**
- Renamed from `html-to-ios-app` (commands are now `/amber-ai-2-ui:…`).
- New platform question in three sections (Native iOS, Native Android, Cross-platform); several platforms per run.
- New platforms: UIKit, Jetpack Compose, Compose Multiplatform (KMP), Flutter, React Native, each with its own architectures, templates, project generator, tests and screenshot capture.
- `feature-builder` replaces `ios-feature-builder`; the test, visual QA and UX agents handle each platform.
- `create_xcode_project.py`: `--ui uikit` and `--info-key`.

**1.1.0**: `chrome_cdp.py` browser fallback; no-parallel simulator tests; `font_names.py` fix.

**1.0.0**: first release (SwiftUI).
