---
name: native-implementation
description: Phases 3–4 of Amber AI 2 UI, run once per selected platform target (iOS SwiftUI/UIKit, Android Compose, KMP, Flutter, React Native). Sets up the project (new via the target's generator, or an existing one after analysing its conventions), scaffolds the selected architecture and imports assets and fonts. Then it implements the app feature by feature to match the HTML design, with working navigation, interactions, validation, mock/live API and build verification. Use after requirements are approved.
---

# Native implementation

Inputs: `state.json`, `Documentation/*` from Phases 1–2, `HTML_Analysis/` (screenshots,
measurements, assets, mock data), the `architecture-patterns` skill and its references.

Never start this phase before Gate B is approved (or the user chose end-to-end mode).

## Platform targets

This skill runs **once per target** in `state.targets`. The fidelity rules, foundation-first order,
parallel feature batches and integration rules below apply to every platform. The **commands and file
locations differ**:

- `ios-swiftui`: everything in this file applies as written.
- `ios-uikit`: the same Xcode flow. Create the project with `create_xcode_project.py --ui uikit`
  (add `--info-key INFOPLIST_KEY_…=…` for permission texts). Folder layout and UIKit specifics are in
  `architecture-patterns/references/ios-uikit/PLATFORM.md`.
- `android-compose`, `android-kmp`, `flutter`, `react-native`: follow that target's
  `architecture-patterns/references/<target id>/PLATFORM.md` for the generator command
  (`scripts/platforms/<target id>/create_project.py`), the folder scaffold, asset and font import, the
  build command and the debug options. Before the first Gradle, pub, npm or CocoaPods download, check
  `state.inputs.downloads`: `allowed` means go ahead, `ask_each_time` means ask the user first.
- Code for each target lives in `<out>/Application/<target id>/`. Per-target documents go in
  `<out>/Documentation/<target id>/`.
- Templates other than `ios-swiftui` are verified by this first build. When the generated project or
  sample code fails to build, fix it in the project and record the fix in
  `Documentation/<target id>/Template_Fixes.md` (file, error, fix).

## Phase 3 — Project setup

### New project
```bash
python3 <plugin_root>/scripts/create_xcode_project.py --name <Name> --bundle-id <id> \
  --dir <out>/Application [--unit-tests] [--ui-tests] [--testing xctest|swift-testing] --ios 17.0
python3 <plugin_root>/scripts/scaffold_architecture.py --arch <arch> \
  --sources <out>/Application/<Name> --features "<Feature1>,<Feature2>,..."
python3 <plugin_root>/scripts/import_assets.py --assets <out>/HTML_Analysis/Assets \
  --catalog <out>/Application/<Name>/Resources/Assets.xcassets --fonts <out>/Application/<Name>/Resources/Fonts
```
- The project uses **file-system-synchronized folders**: any file written under `<Name>/`,
  `<Name>Tests/` or `<Name>UITests/` is in the target. Never edit `project.pbxproj` by hand.
- Feature names come from the screen inventory groups (UpperCamelCase).
- Before importing, rename assets to the names chosen in `Asset_Mapping.md`. Fix every warning
  `import_assets.py` prints (unsupported SVG features, WOFF fonts, 1x-only bitmaps).
- Fonts: TTF/OTF only. If the design uses Google Fonts or WOFF files, ask the user before
  downloading the TTF/OTF of the exact family and weights. Get the PostScript names with
  `python3 <plugin_root>/scripts/font_names.py <Name>/Resources/Fonts/*` and use exactly those
  names in `AppTextStyles` (a wrong name falls back to the system font without any error).
- Copy mock JSON from `HTML_Analysis/MockData/` to `<Name>/Resources/MockData/`. File names must be
  unique across the bundle.
- Build once: `xcodebuild -project <p> -scheme <Name> -destination 'generic/platform=iOS Simulator' build`.

### Existing project
1. Read the project before touching it: `xcodebuild -list`, folder tree, the app entry, 2–3
   representative features, theme/colour files, networking layer, DI, navigation, asset catalogs,
   dependencies (SPM `Package.resolved`, Podfile, Cartfile).
2. Write `Documentation/Existing_Project_Analysis.md`: architecture found, conventions, reusable
   components (map each design component to an existing one, or mark it "new"), networking to reuse,
   where new features go, risks.
3. If the project does not use synchronized folders, new files must be added to the target. Prefer
   creating them inside an existing synchronized folder if there is one. Otherwise ask the user
   whether to convert the group (Xcode: right-click → Convert to Folder) or add files in Xcode.
   Never rewrite `project.pbxproj` with scripts.
4. Do not reformat, rename or restructure existing code. Do not add dependencies without asking.

## Phase 4 — Implementation order

### 4.1 Foundation (sequential, one owner)
1. `DesignSystem/Tokens`: `AppColors`, `AppGradients`, `AppSpacing`, `AppRadius`, `AppTextStyles`
   with **exact** values from `Design_System.md` (hex, sizes, weights, line heights, letter spacing).
2. `DesignSystem/Components`: one reusable component per design component (buttons with all
   states, text fields, cards, list rows, headers, tab bar, sheets, dialogs, badges, …). Each gets a
   `#Preview` that shows all its states.
3. `Core/Network`: endpoints for every API in the API report or proposed spec. DTOs match the JSON.
   `AppEnvironment.defaultEnvironment` is `.mock` without API docs, and `.live(baseURL:)` with docs
   (mock still available through `-use-mock-api`).
4. Navigation: one `Route` case per screen in `Navigation_Flow.md`, sheets/overlays in `Sheet`, a
   `Route(launchValue:)` entry for every screen (visual QA opens screens directly with `-start-route`).
5. App entry and composition root per the architecture reference. `FontRegistrar.registerAll()` at launch.
6. Build. Zero errors before features start.

### 4.2 Features (parallel batches)
Split the work by feature. Up to 4 `feature-builder` subagents per batch, each given:
plugin_root, architecture, its feature name, its screens (IDs), and the paths of the spec sections,
screenshots, measurements and stories that apply. Each subagent:
- writes only inside its own feature folder (and `Resources/MockData/<its endpoints>*.json` if missing);
- uses existing tokens and components, and never edits shared files. If it needs a new shared
  component or a token change, it says so in its report and the orchestrator adds it between batches;
- reports the files it created, components it needs, deviations from the design, and open questions.

After each batch, the orchestrator builds the project and fixes or routes every error.

### 4.3 Integration
Wire every route and sheet into the navigation owner. Walk the `Navigation_Flow.md` interaction
table row by row and make sure each ✅ row works in the app. Build with zero errors and no new warnings.

## Fidelity rules (what "match the HTML" means)

- **Layout**: use measured paddings, spacing, sizes and radii. CSS px = pt when the viewport width
  equals the device width in points. Reproduce fixed headers/footers (`safeAreaInset(edge:)`),
  sticky elements (`ScrollView` + `pinnedViews` or an overlay), horizontal carousels
  (`ScrollView(.horizontal)` + `scrollTargetBehavior`).
- **Safe areas**: the HTML has no notch. Place content relative to the safe area, and extend
  backgrounds with `.ignoresSafeArea()`. Note in the comparison doc where the top inset makes the
  layout differ.
- **Typography**: custom font, size, weight, line height (via `textStyle`), letter spacing, transform. Same wrapping and truncation behaviour.
- **Colours and gradients**: tokens only, no inline hex in feature code. Use `LinearGradient(cssAngle:)` for CSS angles.
- **Images**: original assets, same frame and `contentMode` (`object-fit: cover` → `.scaledToFill()` + `.clipped()`).
- **Interactions**: every ✅ interaction in `Navigation_Flow.md` works the same way: navigation,
  sheets (`presentationDetents` matching the HTML sheet height), dialogs, toggles, tabs,
  expand/collapse, validation messages, loading and disabled states.
- **States**: loading (with the mock latency), empty, error with retry, and success, as observed
  in the HTML. States from approved gap decisions are implemented as decided.
- **Do not invent** features, screens or business rules that neither the HTML nor the approved
  requirements contain. Gaps that were left open keep the HTML behaviour plus a `// TODO(UX-xx)` comment.

## Verification at the end of Phase 4

- `xcodebuild … build` succeeds. Record the command and result for the README.
- Launch on the simulator chosen at intake (`-destination id=<UDID>`) with `-use-mock-api`, and
  click through the main flow once (screenshot or XCUITest smoke test) before handing over to tests and visual QA.
- `state.features[*].status = "done"`; `phases.implementation = "done"`.
