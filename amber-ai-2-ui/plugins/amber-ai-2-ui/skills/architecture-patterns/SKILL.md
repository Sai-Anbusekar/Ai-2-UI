---
name: architecture-patterns
description: Reference implementations for every platform and architecture Amber AI 2 UI supports. These are Native iOS (SwiftUI, UIKit), Native Android (Jetpack Compose), Compose Multiplatform (KMP), Flutter and React Native. Each comes with its architectures (MVVM, MVVM-C, VIPER, Clean, MVI, BLoC, Riverpod, Provider, Redux Toolkit, Zustand, MVVM hooks). They cover folder layout, responsibilities and dependency rules, the networking layer with a mock/live switch, design tokens, navigation, and a Login→Home sample with tests. Use whenever generating or reviewing app code for a selected target.
---

# Architecture patterns

Each target has a folder under `references/<target id>/`:

| Target id | Platform | Read first | Architectures (file = id) | Status |
|---|---|---|---|---|
| `ios-swiftui` | Native iOS · SwiftUI | `shared-foundation.md` | `mvvm` · `mvvm-c` · `viper` · `clean-mvvm` | Compile- and test-verified |
| `ios-uikit` | Native iOS · UIKit | `PLATFORM.md`, `shared-foundation.md` | `mvvm` · `mvvm-c` · `viper` · `clean-mvvm` | Project generator tested; verified on first build |
| `android-compose` | Native Android · Kotlin + Jetpack Compose | `PLATFORM.md`, `shared-foundation.md` | `mvvm` · `mvi` · `clean-mvvm` | Generator + SVG converter tested; verified on first build |
| `android-kmp` | Compose Multiplatform (Android + iOS) | `PLATFORM.md`, `shared-foundation.md` | `mvvm` · `mvi` · `clean-mvvm` | Generator + iOS wrapper project tested; verified on first build |
| `flutter` | Flutter (iOS + Android) | `PLATFORM.md`, `shared-foundation.md` | `bloc` · `riverpod` · `provider-mvvm` · `clean-bloc` | Code passes `dart analyze`; verified on first build |
| `react-native` | React Native · TypeScript (iOS + Android) | `PLATFORM.md`, `shared-foundation.md` | `redux-toolkit` · `zustand` · `mvvm-hooks` · `clean` | zustand, mvvm-hooks, clean pass `tsc` and Jest; verified on first build |

"Verified on first build" means the app code was not compiled yet (the scripts were run and checked). The first Phase 3
build of a generated project checks them. Fix what fails in the generated project and log it in
`Documentation/<target id>/Template_Fixes.md`.

For `ios-swiftui`, the iOS details (toolchain, build/test commands, launch arguments, screenshot capture)
are in `skills/native-implementation`, `skills/test-generation` and `skills/visual-validation`.
For every other target, the same information is in its `PLATFORM.md`.

Treat the sample code as the pattern to follow, not text to paste: replace the sample screens, tokens and
endpoints with the real ones from the analysis documents.

## Rules for every platform

- One type, class or component per file. File name = type name in the platform's convention.
  Files go in the folder the reference assigns to that responsibility.
- Dependencies are injected (constructor, provider or container), typed as interfaces/protocols where tests need a seam.
  No hidden singletons besides the environment/launch-options reader at the composition root.
- UI state is owned by the architecture's state holder (ViewModel, Presenter, Bloc, Notifier, store, hook),
  never by views. Networking is async (async/await, coroutines, Futures, Promises).
- No force unwraps, `!!`, `as!` or unchecked casts outside tests.
- Every interactive element and every asserted text gets a test id `<screen>.<element>`:
  `accessibilityIdentifier` (iOS), `Modifier.testTag` (Compose), `Key`/`Semantics.identifier` (Flutter), `testID` (React Native).
- Copy (titles, labels, errors) is verbatim from the HTML; error messages from the API report win over generic ones.
- Previews/storybook-style previews where the platform has them (`#Preview`, `@Preview`), using mock data.
- Mock vs live is decided only in the environment/launch options. Feature code never checks which one is active.
- The same debug options exist on every platform: use mock API, API base URL, mock scenario, UI testing,
  start route (iOS launch arguments, Android intent extras, Flutter `--dart-define`, React Native launch
  arguments). Visual QA relies on start route.

## Existing projects

The existing project's conventions beat these references. Before writing code, compare state management,
navigation, networking, DI, design-system location and file naming. Write the mapping into
`Documentation/<target id>/Existing_Project_Analysis.md` and follow it. If the requested architecture
conflicts with the project's, ask the user which wins.

## Choosing when the user is unsure

- **iOS:** small app → MVVM; many flows and deep links → MVVM-C; large team with strict boundaries → VIPER; long-lived product → Clean + MVVM.
- **Android/KMP:** default MVVM; complex screen state with many events → MVI; long-lived product with several data sources → Clean + MVVM.
- **Flutter:** default BLoC; lighter apps → Riverpod; simplest → Provider (MVVM); long-lived → Clean + BLoC.
- **React Native:** shared global state → Redux Toolkit; lighter → Zustand; screen-local logic → MVVM hooks; long-lived → Clean.
