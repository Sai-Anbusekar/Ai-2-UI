---
name: project-intake
description: Phase 0 of Amber AI 2 UI. Collects and validates every input for turning an HTML mobile design into an app. Inputs are the target platforms (Native iOS SwiftUI/UIKit, Native Android Compose/KMP, cross-platform Flutter/React Native), an architecture per platform, user stories, tests, API documentation, a new or existing project, and the approval-gate mode. Writes .html2app/state.json. Use at the start of /amber-ai-2-ui:start or whenever the run's configuration must be changed.
---

# Project intake

Goal: one validated configuration, written to `<out>/.html2app/state.json`, with nothing left to guess.
Ask only about what `$ARGUMENTS`, attached files and the project folder do not already answer.

## 1. Parse what you already have

- From the arguments: the first path is the HTML design; `--api`, `--stories`, `--project`, `--out`.
- Files the user attached to the chat count as uploads. Use their paths.
- Look for candidates in the working directory (depth 3), skipping `node_modules`, `.git`, `build`, `Pods` and `GeneratedMobileApp`:
  - designs: `*.html`, `*.htm`, `*.zip`
  - API docs: `*openapi*`, `*swagger*`, `*.postman_collection.json`, `*api*.json|yaml|yml|pdf|md`
  - stories: `*stor*`, `*requirement*`, `*.feature`, `*BRD*`, `*.docx`, `*.xlsx`, `*.csv`
  - existing projects: `*.xcodeproj`, `*.xcworkspace`, `settings.gradle(.kts)`, `pubspec.yaml`, `package.json` containing `react-native`
  Offer what you find as answer options, so the user can pick instead of typing.

## 2. Round 1a: target platforms (one AskUserQuestion call, three questions)

The platforms come in **three sections**. The user picks **at most one option per section** and
**at least one section overall**. Ask the three sections as three questions in the same call:

1. **Native iOS** (header "iOS"):
   - `SwiftUI` — declarative UI, iOS 17+ (fully build-verified templates)
   - `UIKit` — programmatic UIKit view controllers, iOS 17+
   - `No native iOS app`
2. **Native Android** (header "Android"):
   - `Native Android (Jetpack Compose)` — Kotlin + Jetpack Compose
   - `Android KMP (Compose Multiplatform)` — one Kotlin codebase with shared Compose UI and logic, runs on Android **and iOS**
   - `No native Android app`
3. **Cross-platform** (header "Cross-plat."):
   - `Flutter` — Dart, one codebase for iOS and Android
   - `React Native` — TypeScript (bare React Native CLI), one codebase for iOS and Android
   - `No cross-platform app`

Validation:
- If all three answers are "No …", explain that at least one platform is needed and ask again.
- Several sections may be chosen (for example SwiftUI + Jetpack Compose). The analysis and the
  three documents are produced **once** and shared. Each app is then built, tested and visually checked in turn.
- Overlap warnings (allowed, but confirm once): KMP already produces an iOS app, so KMP + a native iOS
  choice builds two iOS apps; Flutter or React Native with native choices builds the same platform twice.

Record each selection as a **target** with an id:

| Choice | target id | Templates |
|---|---|---|
| SwiftUI | `ios-swiftui` | `architecture-patterns/references/ios-swiftui/` (build-verified) |
| UIKit | `ios-uikit` | `references/ios-uikit/` |
| Native Android (Jetpack Compose) | `android-compose` | `references/android-compose/` |
| Android KMP (Compose Multiplatform) | `android-kmp` | `references/android-kmp/` |
| Flutter | `flutter` | `references/flutter/` |
| React Native | `react-native` | `references/react-native/` |

Templates other than `ios-swiftui` were written without a build. Tell the user once: "these are verified
on the first project build in Phase 3, and fixed there if needed".

## 3. Round 1b: architecture per target + the core choices (one call, up to four questions)

**Architecture**, one question per selected target (header = the platform name). The options depend on the platform:

| Target | Options |
|---|---|
| `ios-swiftui`, `ios-uikit` | `MVVM` · `MVVM-C` · `VIPER` · `Clean Architecture + MVVM` |
| `android-compose`, `android-kmp` | `MVVM` · `MVI` · `Clean Architecture + MVVM` |
| `flutter` | `BLoC` · `Riverpod` · `Provider (MVVM)` · `Clean Architecture + BLoC` |
| `react-native` | `Redux Toolkit` · `Zustand` · `MVVM (hooks)` · `Clean Architecture` |

Architecture ids (as used by the reference files): `mvvm`, `mvvm-c`, `viper`, `clean-mvvm`, `mvi`, `bloc`,
`riverpod`, `provider-mvvm`, `clean-bloc`, `redux-toolkit`, `zustand`, `mvvm-hooks`, `clean`.

Then the core choices. Put them in the same call if there is room (at most 4 questions per call),
otherwise in the next call:

1. **User stories** (header "Stories"): `I have user stories` · `Generate from the design` · `I have some, fill the gaps`
2. **Test cases** (header "Tests"): `Unit + UI tests` · `Unit tests only` · `UI tests only` · `No tests`
   (Integration or API tests can be typed under "Other".)
3. **API documentation** (header "API"): `I have API documentation` · `No API docs, use mock data`

## 4. Round 2: project and working style (only the questions that apply)

1. **Project** (header "Project"): `Create new projects` · `Add to my existing project(s)`
2. **Approval gates** (header "Gates"): `Pause for approval after each phase (Recommended)` · `Run end to end`
3. *If tests and an iOS target:* **iOS test framework** (header "iOS tests"): `XCTest + XCUITest` · `Swift Testing + XCUITest`.
   Other platforms use their standard stack from PLATFORM.md (JUnit + Compose UI test, kotlin.test,
   flutter_test + integration_test, Jest + RNTL + Detox).
4. *If API docs:* **Live API testing** (header "Live test"): `Read-only (GET) calls to a test server` · `Analyse the documents only` · `Full testing incl. POST/PUT/DELETE`
5. *If any non-SwiftUI target:* **Downloads** (header "Downloads"): the toolchain downloads dependencies on the first build
   (Gradle and Maven libraries for Android/KMP, pub packages for Flutter, npm packages and CocoaPods
   for React Native). Options: `Allow downloads when building (Recommended)` · `Ask me before each download`.
   Never download without one of these answers.

## 5. Collect paths and details

Ask in plain chat (or AskUserQuestion with discovered candidates) for each that is missing:

- HTML design path (file, folder or zip). **Required.**
- User stories file(s), if the mode is `provided` or `partial`.
- API document(s), if the mode is `docs`. If live testing was chosen, also the **base URL** of the
  test server. For auth, the user sets an environment variable or writes a local file outside the
  project, and gives you only its name or path. Never ask for secrets in chat; never write them to files.
- Existing project(s): one path per target (`.xcodeproj`/`.xcworkspace`, Gradle root, Flutter root, RN root).
- New projects: the **app name** (suggest one from the HTML `<title>`) and **one app id** used everywhere
  (`com.example.<name>`: the iOS bundle id, Android applicationId/package, and Flutter org + name).
  Platform naming: Xcode targets UpperCamelCase (`DriveSafe`), Flutter package snake_case (`drive_safe`),
  RN project UpperCamelCase.
- iOS deployment target 17.0, Android minSdk 26 (defaults; change only if asked).
- Output folder: default `./GeneratedMobileApp`. Each target gets its own folder under it: `Application/<target id>/`.

## 6. Validate before writing state

- HTML: run `python3 -I <plugin_root>/scripts/analyze_html_source.py <html> --out <out>/HTML_Analysis` now.
  If several entry points exist, ask which are in scope.
- API docs: JSON/YAML OpenAPI or Postman → `probe_api.py --spec <file> --out <out>/Documentation/api_probe`
  (inventory only). PDF/Word/Markdown: read them and confirm you can see endpoints.
- Stories: confirm the file is readable and count stories.
- Tooling, **per selected target**; report missing tools now with the install hint from that target's PLATFORM.md:
  - iOS targets and KMP/Flutter/RN iOS builds: `xcodebuild -version` (16+), an iPhone simulator. Record its UDID
    (`xcrun simctl list devices available -j`) and use `-destination id=<UDID>`.
  - Android/KMP/Flutter/RN Android builds: `java -version` (17), `$ANDROID_HOME` or `~/Library/Android/sdk`,
    `adb`, an AVD (`emulator -list-avds`). Record the AVD name.
  - Flutter: `flutter --version`. React Native: `node --version` (18+), `pod --version`.
  - Browser for Phase 1: Google Chrome (no download) or Node/npx for Playwright.
- Disk space: warn if less than 10 GB is free and Android, KMP, Flutter or React Native is selected.

## 7. Write state and confirm

Create `<out>/.html2app/state.json` following the contract in the `start` command, with `phases.intake = "done"`
and one entry per target in `targets`. Show a compact summary:

```
Design:        ./designs/app.zip (index.html, 14 candidate screens)
Targets:       iOS · SwiftUI · MVVM            → Application/ios-swiftui/BankingApp.xcodeproj
               Android · Jetpack Compose · MVI  → Application/android-compose/
               Flutter · BLoC                   → Application/flutter/banking_app
User stories:  generate from design
Tests:         Unit + UI
API:           Postman collection, read-only live test against https://staging.example.com
App id:        com.example.bankingapp (new projects)
Downloads:     allowed when building
Gates:         pause after each phase
```

Then hand back to the orchestrator for the Phase 0 gate.
