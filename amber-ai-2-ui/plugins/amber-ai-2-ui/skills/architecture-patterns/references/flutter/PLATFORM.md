# Flutter platform guide

> Templates written without a build; verified on first project build (v2.0.0).
> Toolchain facts below were read from this Mac's Flutter SDK (3.47.5) and its templates; package
> APIs from the local pub cache where available. Correct this file after the first real build.

Read order for Flutter projects: this file → `shared-foundation.md` → one architecture file.

| `state.inputs.architecture` | Reference | Feature root | State / navigation owner |
|---|---|---|---|
| `bloc` | `bloc.md` | `lib/features/<f>/{bloc,view,widgets}` + `lib/data/` | Bloc/Cubit per screen; view `BlocListener` → go_router |
| `riverpod` | `riverpod.md` | `lib/features/<f>/{providers,view,widgets}` + `lib/data/` | `Notifier` per screen; `ref.listen` → go_router |
| `provider-mvvm` | `provider-mvvm.md` | `lib/features/<f>/{view_models,views,widgets}` + `lib/data/` | `ChangeNotifier` view model; view awaits outcome → go_router |
| `clean-bloc` | `clean-bloc.md` | `lib/presentation/<f>/…` + `lib/domain/` + `lib/data/` + `lib/di/` | Bloc per screen built by `AppContainer`; go_router |

Choosing when the user is unsure: small app, one developer → **provider-mvvm**; most teams and
most apps → **bloc**; teams already using Riverpod or wanting compile-safe DI without
`BuildContext` → **riverpod**; long-lived product with business rules and several data sources →
**clean-bloc**. An existing project's state-management choice always wins (see "Existing projects").

## 1. Toolchain

- Flutter **3.47.5** stable, Dart **3.13.4** (`flutter --version` on this Mac, 2026-11). Record the
  version in the project README. Minimum for these templates: Flutter 3.27 (for
  `Color.withValues`, `Semantics(identifier:)`) and Dart 3.5.
- `environment: sdk:` — keep what `flutter create` writes (`^3.13.4` here). Do not lower it.
- iOS: Xcode 26 + CocoaPods installed. New Flutter versions integrate plugins with Swift Package
  Manager when every plugin supports it and fall back to CocoaPods otherwise; both work.
- Android: Android SDK + AVD `Pixel_7` (1080 × 2400 px, 2.625 dpr → **412 dp wide**). Gradle files
  are Kotlin DSL (`android/app/build.gradle.kts`).
- `flutter doctor -v` once at Phase 3 start; report missing pieces instead of installing them.

## 2. Project creation (Phase 3)

```bash
python3 <plugin_root>/scripts/platforms/flutter/create_project.py \
  --name shop_app --org com.example --dir <out>/Application/shop_app \
  --arch bloc|riverpod|provider-mvvm|clean-bloc --features "login,home"
```

The script runs `flutter create --no-pub --org <org> --project-name <name> --platforms ios,android <dir>`
when the directory has no `pubspec.yaml` (offline: it uses the SDK's bundled templates, and
`--no-pub` skips the package download), then overlays:

- `pubspec.yaml`: pinned dependencies for the architecture, `flutter: assets:` for
  `assets/mockdata/`, `assets/icons/`, `assets/images/`, a commented `fonts:` block;
- `analysis_options.yaml` (flutter_lints + stricter rules);
- the `lib/` folders for the architecture and features, placeholder files for every shared
  foundation file (comment-only Dart libraries, so the project still compiles);
- `test/`, `integration_test/`, `test_driver/integration_test.dart` (screenshot driver);
- `assets/mockdata/` (Login sample mocks when `login` is a feature), `assets/icons/`,
  `assets/images/`, `fonts/`.

It never overwrites user files. Only flutter create's default `lib/main.dart` and
`test/widget_test.dart` are replaced. On an existing project it only adds missing pubspec
dependencies, asset/font folders, mock data and the screenshot driver; `--scaffold-existing`
also adds the `lib/` placeholders. Re-running it is safe (idempotent).

Verification done without a build (v2.0.0 authoring): `flutter create --no-pub` + the overlay ran
offline on this Mac, and every Dart block in these references passed `dart analyze` with zero
issues against the real `http`, `flutter_secure_storage`, `shared_preferences`, `flutter_svg`,
`provider` and `flutter_riverpod 2.6.1` sources from the pub cache. `go_router`, `flutter_bloc`,
`equatable`, `bloc_test` and `mocktail` were not cached and were analysed against API stubs, so
calls into those packages are unverified until the first `flutter pub get`. No test was run.

Identifiers: iOS bundle id is `<org>.<lowerCamelName>` (`com.example.shopApp`), Android
`applicationId` is `<org>.<name>` (`com.example.shop_app`). Change both in Xcode /
`build.gradle.kts` if the user gave a specific bundle id.

**`flutter pub get` downloads packages.** Phase 3 must ask the user before running it ("Run
`flutter pub get` now? It downloads ~N packages into ~/.pub-cache."). `flutter build`, `flutter
test` and `flutter run` also run pub get implicitly, so the same consent covers them. If the user
declines, stop after the overlay and list the commands.

## 3. Packages (pinned)

| Package | Pin | Used by | Why |
|---|---|---|---|
| `go_router` | `^16.0.0` | all | Declarative routes, `initialLocation` for START_ROUTE, deep links, redirects. Flutter team package. |
| `http` | `^1.4.0` | all | Chosen over dio: Dart-team package, tiny, no interceptor magic; `MockClient` in `package:http/testing.dart` makes the live client testable; the app needs only JSON + bearer token. Use dio only if the existing project does. |
| `flutter_secure_storage` | `^9.2.4` | all | Access token in Keychain / Android encrypted storage. |
| `shared_preferences` | `^2.5.3` | all | Theme override and non-secret preferences only. |
| `flutter_svg` | `^2.2.0` | all | SVG icons from the HTML used directly. |
| `flutter_bloc` | `^9.1.1` | bloc, clean-bloc | `Bloc`/`Cubit`, `BlocProvider`, `RepositoryProvider`. |
| `equatable` | `^2.0.7` | bloc, clean-bloc | Value equality for states and events (bloc drops equal states). |
| `flutter_riverpod` | `^2.6.1` | riverpod | `Notifier` + `ProviderScope` overrides. 2.6.1 is what this Mac's pub cache already holds; Riverpod 3 differences are listed at the end of `riverpod.md`. |
| `provider` | `^6.1.5` | provider-mvvm | `ChangeNotifierProvider`, `MultiProvider`. |
| dev `bloc_test` | `^10.0.0` | bloc, clean-bloc | `blocTest`. |
| dev `mocktail` | `^1.0.4` | all | Mocks without code generation. |
| dev `flutter_lints` | `^6.0.0` | all | Same as the flutter create template. |
| dev `integration_test`, `flutter_driver` | `sdk: flutter` | all | Device tests and the screenshot tour. |

Not used: `json_serializable`/`freezed` (need build_runner; hand-written `fromJson` is the rule),
`get_it` (constructor injection is enough), `dio`. Caret pins accept newer minor/patch releases;
`pubspec.lock` (commit it) records what was resolved. If `pub get` fails on a pin, report the
resolver message to the user and propose the nearest version it suggests; never edit pins silently.

## 4. Folder layout

Shared by all architectures (details in `shared-foundation.md`):

```
<project>/
├── pubspec.yaml  analysis_options.yaml
├── lib/  main.dart · app/ · core/{config,network,storage,utils}/ · design_system/{tokens,components}/
│         + architecture folders (data/, features/ | domain/, data/, presentation/, di/)
├── assets/mockdata/  assets/icons/  assets/images/
├── fonts/                         TTF/OTF files listed under flutter: fonts:
├── test/                          unit + widget tests (mirror lib/ paths), test/doubles/
├── integration_test/              device tests and screenshot_tour_test.dart
├── test_driver/integration_test.dart   host side of flutter drive (saves screenshots)
├── ios/  android/                 generated; touch only for bundle id, permissions, icons
```

Feature names: snake_case folder and file names (`product_detail/`), UpperCamelCase types
(`ProductDetailScreen`). One public widget/class per file, file name = snake_case type name
(private helper widgets may share the file).

## 5. Theming

- Tokens from `Design_System.md` → `AppColors` (a `ThemeExtension`, `light` and `dark`),
  `AppTextStyles`, `AppSpacing`, `AppRadius`, `AppGradients`. Feature code uses tokens only:
  `context.appColors.primary`, never inline `Color(0x…)`.
- `AppTheme.light()/dark()` build `ThemeData` (Material 3) from the tokens and register the
  extension. Component themes (app bar, bottom sheet, snack bar) are set there once.
- In-app override: `ThemeController` (`ValueNotifier<ThemeMode>`) persisted with
  shared_preferences; `MaterialApp.themeMode` follows it. If the HTML has no dark mode, keep
  `ThemeController.defaultMode = ThemeMode.light` and `AppColors.dark` equal to the light values,
  and record that in Visual_Comparison.md (do not invent a dark palette).
- Material defaults that differ from HTML and must be overridden per component: ink ripple
  (disabled globally with `NoSplash`), `surfaceTintColor` on elevated surfaces, 48 px minimum tap
  targets (`MaterialTapTargetSize`), default `InputDecoration` paddings, bottom sheet max width 640.

## 6. Typography

- Bundle font files in `fonts/` and declare them; the family name is what `TextStyle.fontFamily`
  uses (not the PostScript name):
  ```yaml
  flutter:
    fonts:
      - family: Inter
        fonts:
          - asset: fonts/Inter-Regular.ttf
          - asset: fonts/Inter-SemiBold.ttf
            weight: 600
  ```
- TTF/OTF only (no WOFF/WOFF2). Google Fonts / WOFF in the design: ask the user before
  downloading the TTF/OTF of the exact family and weights (no `google_fonts` package: it fetches
  at runtime). Variable fonts work: `FontWeight` drives the `wght` axis in this Flutter version.
- CSS → `TextStyle`: `font-size` → `fontSize`; `line-height` → `height: lineHeight / fontSize`
  plus `leadingDistribution: TextLeadingDistribution.even` (CSS half-leading); `letter-spacing`
  px → `letterSpacing` (em → em × fontSize); `font-weight` → `FontWeight.wNNN`;
  `text-transform: uppercase` → uppercase the string in code.
- Units: CSS px = Flutter logical px 1:1 **when the HTML viewport width equals the device width**
  (iPhone 15/16 Pro: 393). On the Pixel 7 (412 dp) the same values give a slightly wider layout —
  expected, document it, do not scale tokens.
- A missing font asset or wrong family name silently falls back to the platform font. Check a
  screenshot after adding fonts.

## 7. Assets

- SVG icons go to `assets/icons/` and are drawn with `AppSvgIcon` (`flutter_svg`), tinted with
  `ColorFilter.mode(color, BlendMode.srcIn)` when single-colour.
- flutter_svg does not support: `<foreignObject>`, CSS `<style>` blocks with complex selectors,
  filters (`feGaussianBlur`, drop shadows), masks in some forms, `<text>` with web fonts, SMIL
  animation. `import_assets.py` warnings apply: flatten such SVGs or export PNGs (1x/2x/3x in
  `assets/images/` + `2.0x/`, `3.0x/` sub-folders).
- Bitmaps: `Image.asset('assets/images/hero.png', fit: BoxFit.cover)`; `object-fit: cover` →
  `BoxFit.cover` inside a `ClipRRect` with the measured radius.
- Every asset folder used must be listed under `flutter: assets:` (folders are not recursive).

## 8. Navigation

- go_router; one `GoRoute` per screen in `Navigation_Flow.md`, paths in `AppRoutes`.
  `context.go` replaces the stack (login → home), `context.push` adds a page (back button),
  `context.pop` returns. Tabs: `StatefulShellRoute.indexedStack` with the HTML tab bar as the
  shell's bottom bar.
- Objects passed with `extra` are lost on deep links / process restore: production screens load
  their data by id; `extra` is a shortcut for the sample flow and START_ROUTE.
- Bottom sheets: `showAppBottomSheet(context, testId: …, builder: …)` — radius `AppRadius.sheet`,
  backdrop colour from the HTML, height from the measured sheet (`SizedBox(height: …)` or
  `DraggableScrollableSheet` for resizable sheets). Dialogs: `showDialog` with a custom `Dialog`.
- Android back button / iOS swipe-back come for free with `push`; block them only where the HTML
  flow has no way back (`PopScope(canPop: false)`).

## 9. Test ids

- Every interactive element and every asserted text gets `<screen>.<element>`:
  `Key('login.email')` on the widget the test drives (`TextField`, button, `Text`) for
  `find.byKey`, and `TestId('<id>', child: …)` = `Semantics(identifier: id, container: true)`
  for native automation (Android `resource-id`, iOS `accessibilityIdentifier`; available in this
  SDK, checked in `semantics.dart`). Shared components take a `testId` and do both.
- Derived ids: `<id>.error`, `<id>.reveal`, list rows `<screen>.<list>.<index>`.

## 10. Debug options (dart-defines)

| Define | Effect |
|---|---|
| `USE_MOCK_API=true` | `MockApiClient` with `assets/mockdata` |
| `API_BASE_URL=https://…` | `HttpApiClient` against that base URL |
| `MOCK_SCENARIO=auth_login=invalid_credentials,accounts=empty` | scenario files `<mockFile>__<scenario>.json` |
| `UI_TESTING=true` | in-memory token/theme stores, no text scaling, allows START_ROUTE in non-debug builds |
| `START_ROUTE=/home` | initial go_router location (sample data where a screen needs input) |

They are read with `bool/String.fromEnvironment` in `LaunchOptions` (compile time: changing
one means rebuilding). In debug and UI_TESTING builds `LaunchOptions` also reads the same keys
from the **process environment**, so one installed build can open any screen: on the iOS
simulator `SIMCTL_CHILD_START_ROUTE=/home xcrun simctl launch <udid> <bundle id>` (simctl
forwards `SIMCTL_CHILD_*` variables). On Android use the launch intent instead:
`adb shell am start -n <appId>/.MainActivity --es route /home` (FlutterActivity's `route` extra
becomes the platform default route, which go_router uses instead of `initialLocation`).

## 11. Commands

```bash
flutter pub get                                   # after user consent (downloads)
flutter analyze                                   # zero errors and warnings before features start
flutter test                                      # unit + widget tests (host, fast)
flutter test integration_test -d <device-id>      # device tests (simulator UDID / emulator-5554)
flutter build ios --simulator --debug --dart-define=USE_MOCK_API=true --dart-define=UI_TESTING=true
#   → build/ios/iphonesimulator/Runner.app
flutter build apk --debug --dart-define=USE_MOCK_API=true --dart-define=UI_TESTING=true
#   → build/app/outputs/flutter-apk/app-debug.apk
flutter run -d <id> --dart-define=USE_MOCK_API=true --dart-define=START_ROUTE=/home
flutter devices                                   # ids; boot first: open -a Simulator / flutter emulators --launch Pixel_7
```

Phase 4 build check: `flutter analyze` + `flutter build ios --simulator --debug` (+ `flutter build
apk --debug` when Android is in scope). Record commands and results for the README.

## 12. Screenshots for visual QA

**Reliable option: the integration_test screenshot tour with `flutter drive`.** It runs in-process
with mocks injected directly (no dart-define rebuild per scenario), reaches every state (open
sheets, validation errors, scrolled lists) and works on both the iOS simulator and the Android
emulator. `takeScreenshot` was checked in this SDK: iOS renders the app's windows; Android needs
`convertFlutterSurfaceToImage()` first.

```dart
// File: test_driver/integration_test.dart
import 'dart:io';

import 'package:integration_test/integration_test_driver_extended.dart';

/// Host side: saves every `binding.takeScreenshot(name)` to `$SCREENSHOT_DIR/<name>.png`.
Future<void> main() => integrationDriver(
      onScreenshot: (String name, List<int> bytes, [Map<String, Object?>? args]) async {
        final dir = Platform.environment['SCREENSHOT_DIR'] ?? 'build/screenshots';
        final file = File('$dir/$name.png');
        await file.parent.create(recursive: true);
        await file.writeAsBytes(bytes);
        return true;
      },
    );
```

```dart
// File: integration_test/screenshot_tour_test.dart  (bloc / provider-mvvm App signature shown)
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:shop_app/app/app.dart';
import 'package:shop_app/app/app_dependencies.dart';

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  Future<void> shot(WidgetTester tester, String name) async {
    await tester.pumpAndSettle();
    await binding.takeScreenshot(name);
  }

  testWidgets('screenshot tour', (tester) async {
    await tester.pumpWidget(App(dependencies: AppDependencies.test()));
    if (Platform.isAndroid) await binding.convertFlutterSurfaceToImage();
    await shot(tester, '02_login__initial');

    await tester.tap(find.byKey(const Key('login.submit')));
    await shot(tester, '03_login__validation');

    await tester.enterText(find.byKey(const Key('login.email')), 'priya@example.com');
    await tester.enterText(find.byKey(const Key('login.password')), 'password123');
    await tester.tap(find.byKey(const Key('login.submit')));
    await shot(tester, '05_home__initial');

    await tester.tap(find.byKey(const Key('home.transfer')));
    await shot(tester, '06_transfer__sheet');
  });
}
```

```bash
SCREENSHOT_DIR=<out>/Visual_QA/round_<n> flutter drive -d <device-id> \
  --driver=test_driver/integration_test.dart --target=integration_test/screenshot_tour_test.dart \
  --dart-define=UI_TESTING=true
sips --resampleWidth 393 <out>/Visual_QA/round_<n>/*.png      # match the HTML viewport width
```

Riverpod: pump `testApp()` (ProviderScope with overrides) instead; clean-bloc:
`App(container: AppContainer.test())`. Use separate tests (or `App(initialLocation: …)`) for
error scenarios (`AppDependencies.test(scenarios: {...})`). The tour image has no status bar on
iOS; that is an expected difference.

**Quick single-screen captures** (no test code), from one build made with
`--dart-define=USE_MOCK_API=true --dart-define=UI_TESTING=true`:

- iOS simulator: `scripts/capture_sim_screens.py` works for the entry screen as-is
  (`--app build/ios/iphonesimulator/Runner.app --bundle-id com.example.shopApp --base-args ""`,
  routes with `"route": null`). Its `-start-route` launch arguments are ignored by Flutter, so for
  other screens run it once per route with the route in the environment, each into its own
  `--out` folder:
  `SIMCTL_CHILD_START_ROUTE=/home SIMCTL_CHILD_MOCK_SCENARIO= python3 <plugin_root>/scripts/capture_sim_screens.py … --routes home.json --out …/home`.
- Android emulator:
  ```bash
  adb install -r build/app/outputs/flutter-apk/app-debug.apk
  adb shell am start -S -n com.example.shop_app/.MainActivity --es route /home
  sleep 3; adb exec-out screencap -p > <out>/Visual_QA/round_1/05_home__initial.png
  ```
  Mock scenarios on Android need a rebuild with `--dart-define=MOCK_SCENARIO=…` (the intent
  carries only the route), so prefer the tour for error/empty states.

## 13. Fidelity notes and Flutter pitfalls

- **Safe areas**: wrap screen content in `SafeArea`, extend backgrounds by colouring the
  `Scaffold`. The HTML has no notch; note top-inset differences in Visual_Comparison.md.
- **Fixed header/footer**: `Scaffold(appBar:/bottomNavigationBar:)` or a `Column` with an
  `Expanded` scroll area; sticky sections: `CustomScrollView` + `SliverPersistentHeader(pinned: true)`.
  Carousels: `PageView` (`viewportFraction` for peeking cards) or horizontal `ListView`.
- **Shadows**: CSS `box-shadow: x y blur spread color` → `BoxShadow(offset: Offset(x, y),
  blurRadius: blur, spreadRadius: spread, color: …)`. Flutter blur looks slightly softer; compare.
- **Borders**: CSS borders are inside the box with `box-sizing: border-box`; `Border.all` in a
  `BoxDecoration` also paints inside — keep the measured outer size on the container.
- **Text**: Flutter does not clip descenders the same as WebKit; `maxLines` + `overflow:
  TextOverflow.ellipsis` for CSS `text-overflow`. `TextScaler` follows system settings in real
  use — never lock it in production, only in UI_TESTING builds.
- **Keyboard**: `Scaffold.resizeToAvoidBottomInset` (default true) shrinks the body; forms must
  scroll (`SingleChildScrollView`).
- **pumpAndSettle hangs** when an animation never ends (indeterminate spinner shown forever, a
  looping Lottie). Use `pump(duration)` for those screens.
- **Fake async in widget tests**: real I/O (`File`, `HttpClient`) never completes inside
  `testWidgets`; use `MockApiClient` (assets load synchronously in tests) or `tester.runAsync`.
- **`BuildContext` after `await`**: check `mounted` / `context.mounted` first.
- **Hot reload keeps state**: after changing dart-defines or `main`, do a full restart or rebuild.
- **Platform channels in host tests**: flutter_secure_storage and shared_preferences have no
  host implementation — tests use `InMemoryTokenStore` and `ThemeController.inMemory()`
  (or `SharedPreferences.setMockInitialValues({})`).
- **iOS simulator release builds** are not supported (`--simulator` builds debug). Performance is
  not representative in debug; never judge animation smoothness from it.
- **Material look leaking in**: default ripple, M3 tonal surface tint, `AppBar` scroll-under
  colour, `TextField` floating labels. Override in `AppTheme` or the component.

## 14. Existing projects

The existing project's conventions beat these references. Before writing code, read
`pubspec.yaml`/`pubspec.lock` (state management, router, http client, DI), `lib/` layout,
`main.dart`, two representative features, theme files and `analysis_options.yaml`. Write the
mapping into `Documentation/Existing_Project_Analysis.md` ("their `DioClient` = our `ApiClient`;
reuse it", "they use auto_route, keep it") and follow it. Do not add packages without asking; if
the requested architecture conflicts with the project's, ask which wins. `create_project.py` on
an existing project only adds missing pubspec entries and folders (it never overwrites sources);
skip it if the project already has its own asset layout.
