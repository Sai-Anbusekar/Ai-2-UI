# Native Android: Kotlin + Jetpack Compose

> **Status: Templates written without a build; verified on first project build (v2.0.0).**
> The iOS references were compiled and tested; these were reviewed by reading only. On the first
> real project, run the build and the sample tests before writing features, fix anything that does
> not compile here first, and record the fix in this file.

Read order: this file → `shared-foundation.md` → the architecture file (`mvvm.md`, `mvi.md`,
`clean-mvvm.md`). Scripts live in `<plugin_root>/scripts/platforms/android-compose/`.

| `state.inputs.architecture` | Reference | Feature root (package) | Navigation owner |
|---|---|---|---|
| `mvvm` | `mvvm.md` | `feature/<feature>/` | `navigation/AppNavHost.kt`; screens get lambdas |
| `mvi` | `mvi.md` | `feature/<feature>/` (+ `core/mvi/`) | `AppNavHost`; effects → lambdas |
| `clean-mvvm` | `clean-mvvm.md` | `presentation/<feature>/` + `domain/` + `data/` + `di/` | `AppNavHost` |

iOS-only architectures (`mvvm-c`, `viper`) map to `mvvm` (coordinator → `AppNavHost` lambdas) or
`clean-mvvm` (VIPER's interactor → use case). Ask the user before substituting.

## 1. Toolchain and pinned versions

| Item | Version / value | Why |
|---|---|---|
| JDK | 17 (`java -version`) | Required by AGP 8.x. `JAVA_HOME` must point to it for `./gradlew`. |
| Android SDK | `~/Library/Android/sdk` (`local.properties` → `sdk.dir`) | platform `android-36`, build-tools 35+, platform-tools, emulator. |
| compileSdk / targetSdk | 36 / 36 | Android 16. Edge-to-edge is enforced from targetSdk 35. |
| minSdk | 26 (default, `--min-sdk`) | Keystore AES-GCM, adaptive icons, VectorDrawable gradients, `java.time`. |
| Gradle (wrapper) | 8.13 (`-bin`) | Minimum for AGP 8.11. |
| Android Gradle Plugin | 8.11.1 | Supports API 36 and Gradle 8.13. AGP 9 changes the Kotlin setup (built-in Kotlin); not used yet. |
| Kotlin + Compose compiler | 2.2.0 (`org.jetbrains.kotlin.plugin.compose` = Kotlin version) | Since Kotlin 2.0 the Compose compiler ships with Kotlin; no separate version to match. |
| kotlinx.serialization | plugin 2.2.0, `kotlinx-serialization-json` 1.8.1 | JSON DTOs and type-safe navigation routes. |
| Compose BOM | 2025.08.00 (Compose 1.9, Material3 1.3.x) | One version for all Compose artifacts. |
| core-ktx / activity-compose | 1.17.0 / 1.10.1 | `enableEdgeToEdge()`, `SharedPreferences.edit {}`. |
| Lifecycle | 2.9.1 | `collectAsStateWithLifecycle`, `viewModel { }` initializer. |
| Navigation-Compose | 2.9.0 | Type-safe `@Serializable` routes, `toRoute()`. |
| Coroutines | 1.10.2 (`-android`, `-test`) | `runTest`, `StandardTestDispatcher`. |
| Networking | OkHttp 4.12.0 (+ `mockwebserver` for tests) | See below. |
| DI | Manual (`AppContainer`) | See below. |
| Preferences | DataStore Preferences 1.1.7 | Theme override and other non-secret settings. |
| Token storage | Android Keystore (AES-256-GCM) + private SharedPreferences | See below. No extra dependency. |
| Unit tests | JUnit 4.13.2, Turbine 1.2.0, coroutines-test | MockK is optional; the references use hand-written fakes. |
| UI tests | Compose `ui-test-junit4` (BOM), androidx.test runner 1.6.2, core-ktx 1.6.1, ext-junit 1.2.1, Espresso 3.6.1 | |
| Images | Coil 3.2.0 (`coil-compose`, `coil-network-okhttp`, `coil-svg`) | Only when the design loads remote images or remote SVGs. Commented out in `app/build.gradle.kts`; ask before enabling. |

All versions live in `gradle/libs.versions.toml`. Change them only together with this table. On
the machine used to write these templates, Gradle 8.13, AGP 8.11.1 and Kotlin 2.2.0 were already in
`~/.gradle`, which keeps the first build's download small.

**Why OkHttp, not Retrofit or Ktor.** The shared foundation needs one generic `send(Endpoint<T>)`
with a `mockFile` per endpoint, a mock/live switch, an envelope rule and a 401 rule, exactly like
the iOS `APIClient`. Retrofit's annotated interfaces duplicate every endpoint and fight the mock
switch (you would mock at the interface instead of at the JSON file). Ktor is a good fit too, but it
adds an engine + content-negotiation stack for no gain on Android-only. OkHttp is small, stable, is
already what Retrofit/Coil use underneath, and `MockWebServer` tests the 401/envelope rules.

**Why manual DI, not Hilt.** One `AppContainer` per app (built by `MainApplication`) is the
composition root, mirroring iOS `AppDependencies`/`AppContainer`. Hilt adds KSP/kapt, a Gradle plugin,
generated code and slower builds; it pays off for large multi-module apps. Use Hilt only if the
existing project already uses it.

**Why Keystore, not EncryptedSharedPreferences or Tink.** `androidx.security:security-crypto`
(EncryptedSharedPreferences) is deprecated. Tink is solid but adds a dependency and keyset
management for a single string. `KeystoreTokenStore` encrypts the token with a non-exportable
Keystore AES-GCM key and keeps only the ciphertext in private prefs (`allowBackup="false"`). If the
app must store more secrets, switch the implementation to Tink (`com.google.crypto.tink:tink-android`)
behind the same `TokenStore` interface.

## 2. Gradle wrapper and downloads (ask first)

The project must be built with the wrapper (`./gradlew`), never a system Gradle. The plugin does
not ship `gradlew`, `gradlew.bat` or `gradle/wrapper/gradle-wrapper.jar`. `create_project.py`
writes `gradle/wrapper/gradle-wrapper.properties` (Gradle 8.13) and prints these options.
**Phase 3 must ask the user before any step that downloads**, stating what and how big:

1. **No download** when a Gradle distribution is already on the machine
   (`~/.gradle/wrapper/dists/gradle-8.13-bin/*/gradle-8.13/bin/gradle`) or `gradle` is on PATH:
   ```bash
   tmp=$(mktemp -d) && touch "$tmp/settings.gradle"
   (cd "$tmp" && <gradle> wrapper --gradle-version 8.13 --distribution-type bin --offline)
   cp "$tmp/gradlew" "$tmp/gradlew.bat" <project>/ && cp "$tmp/gradle/wrapper/gradle-wrapper.jar" <project>/gradle/wrapper/
   chmod +x <project>/gradlew
   ```
   Running it in an empty folder avoids resolving the project's plugins.
2. **Small download (~60 KB)**: `gradlew`, `gradlew.bat` and `gradle/wrapper/gradle-wrapper.jar`
   from `https://raw.githubusercontent.com/gradle/gradle/v8.13.0/...`, then verify:
   `shasum -a 256 gradle/wrapper/gradle-wrapper.jar` against
   `https://services.gradle.org/distributions/gradle-8.13-wrapper.jar.sha256`.
3. **First build downloads**: the Gradle distribution (~135 MB, skipped if already in `~/.gradle`)
   and dependencies (AGP, Kotlin, Compose, AndroidX: roughly 1–2 GB in `~/.gradle/caches` on a clean
   machine) plus ~300–500 MB of build output. Check free space (`df -h ~`) and tell the user.

Never run `sdkmanager` or install SDK packages without asking. AGP may try to auto-install a
missing build-tools/platform; if `android-36` or build-tools 35.0.0 is missing, ask first.

## 3. Project setup (Phase 3)

```bash
python3 <plugin_root>/scripts/platforms/android-compose/create_project.py \
  --name <Name> --package <applicationId> --dir <out>/Application \
  --arch mvvm|mvi|clean-mvvm --features "<Feature1>,<Feature2>" [--min-sdk 26]
```
- Never overwrites existing files (`--force-gradle` rewrites only the Gradle build files).
- Writes the placeholder `app/AppRoot.kt`, `app/LaunchOptions.kt`, `MainActivity`, `MainApplication`,
  the architecture packages, `testutil/MainDispatcherRule.kt`, `LaunchOptionsTest`, `AppLaunchTest`.
- Kotlin files go under `app/src/main/java/<package path>/`. Gradle picks up any new file; there is
  no project file to edit (the Android equivalent of synchronized folders).
- Phase 3 then: obtains the wrapper (section 2, with consent), sets `USE_MOCK_API` / `API_BASE_URL`
  in `app/build.gradle.kts`, sets `ApiEnvelope` in `core/network/AppEnvironment.kt` from the API
  report, imports assets and fonts (sections 6–7), copies mock JSON into
  `app/src/main/assets/mockdata/`, and runs `./gradlew assembleDebug testDebugUnitTest` once.
- Existing Android project: read `settings.gradle(.kts)`, the version catalog, `app/build.gradle(.kts)`,
  the manifest, the theme, the networking/DI stack (Retrofit? Hilt? Koin?), navigation (Compose
  Navigation, Fragments?) and 2–3 features. Write `Documentation/Existing_Project_Analysis.md`
  with the mapping ("their `Retrofit ApiService` = our `ApiClient`, reuse it") and follow it. Never
  bump AGP/Kotlin/Compose versions of an existing project without asking.

## 4. Folder layout

Package-based in a single `:app` module (`<p>` = `app/src/main/java/<package path>`):

| Folder | mvvm | mvi | clean-mvvm |
|---|---|---|---|
| `<p>/` | `MainActivity`, `MainApplication` | same | same |
| `<p>/app/` | `AppContainer`, `AppRoot`, `LaunchOptions` | same | `AppRoot`, `LaunchOptions` |
| `<p>/di/` | — | — | `AppContainer` |
| `<p>/navigation/` | `Routes`, `AppNavHost` | same | same |
| `<p>/core/network/` | client, mock, environment; `services/` | same + `core/mvi/` | client, mock, environment |
| `<p>/core/storage/`, `core/util/` | token, theme prefs, validators | same | same |
| `<p>/designsystem/` | `theme/`, `components/` | same | same |
| features | `feature/<f>/` Screen, ViewModel, UiState | `feature/<f>/` Contract, Reducer, ViewModel, Screen | `presentation/<f>/` + `domain/{model,repository,usecase}` + `data/{remote,remote/dto,mapper,repository}` |
| resources | `app/src/main/res/{drawable,font,values}`, `app/src/main/assets/mockdata/` | same | same |
| tests | `app/src/test/java/<pkg>/...`, `app/src/androidTest/java/<pkg>/...` | same | same |

One top-level class per file where practical (file name = class name); small sealed hierarchies
and their data classes may share a file (`LoginContract.kt`). Package names are lowercase
(`feature/accountsettings`).

## 5. Theming

- `AppColors` (data class) with `LightAppColors` / `DarkAppColors` holding the **measured** tokens,
  provided through `LocalAppColors` and read as `AppTheme.colors.x`. The same tokens are mapped to a
  Material3 `ColorScheme` so Material components (sheets, snackbars, progress) match.
- `Color(0xAARRGGBB)`: CSS `#1A73E8` → `Color(0xFF1A73E8)`; CSS `#1A73E880` → `Color(0x801A73E8)`
  (alpha moves to the front); `rgba(26,115,232,.5)` → `Color(0x801A73E8)`.
- CSS gradients: `cssLinearGradient(angle, stops)` reproduces CSS angle semantics for any box size.
- In-app override: `ThemeMode { System, Light, Dark }` persisted in DataStore
  (`DataStoreThemePreferences`), collected in `AppRoot` and passed to `AppTheme(mode)`. `AppTheme`
  also flips the status/navigation bar icon colours, because `enableEdgeToEdge()` follows the system
  theme, not the override. If the HTML has no dark design, use the light tokens for both and hide
  the override (record it in the gap analysis).
- Window background in `res/values/themes.xml` should be the measured background colour to avoid a
  white flash before Compose draws (add `<item name="android:windowBackground">@color/...</item>`).

## 6. Typography

- Fonts: copy TTF/OTF into `app/src/main/res/font/` with **lowercase, underscore** names
  (`Inter-SemiBold.ttf` → `inter_semibold.ttf`; resource names allow only `[a-z0-9_]` and must start
  with a letter). No PostScript names needed: `FontFamily(Font(R.font.inter_semibold, FontWeight.SemiBold), ...)`.
  Variable fonts: one `Font(R.font.x, weight, variationSettings = FontVariation.Settings(FontVariation.weight(600)))`
  per used weight. WOFF/WOFF2: Android cannot load them; ask before downloading TTF/OTF (same rule as iOS).
- Sizes: **CSS px → sp (text) and dp (layout) 1:1, but only when the HTML viewport width equals the
  device width in dp.** The Pixel 7 is 1080 px / 2.625 = **411 dp** wide, so a 393 px HTML capture
  is 18 dp narrower. Either capture the HTML at 411/412 px, or set the emulator to 393 dp
  (`adb shell wm density 440` → 1080/2.75 = 392.7 dp; reset with `adb shell wm density reset`).
  `capture_screens.py --match-dp-width` does this automatically. Record the choice in
  `Visual_Comparison.md`.
- `TextStyle(fontSize = 16.sp, lineHeight = 24.sp, letterSpacing = (-0.2).sp)` with
  `LineHeightStyle(Alignment.Center, Trim.None)` reproduces CSS half-leading. CSS `letter-spacing`
  in px → `.sp`, in em → `.em`. `text-transform: uppercase` → `text.uppercase()` at the call site.
- `sp` scales with the user's font size. For pixel comparison use font scale 1.0
  (`adb shell settings get system font_scale`); never convert text to `dp` to "fix" that.
- Line breaking differs slightly from WebKit. Compare wrapping on long strings; use
  `maxLines`/`overflow = TextOverflow.Ellipsis` exactly where the CSS clamps or ellipsises.

## 7. Assets

- **SVG → VectorDrawable** (preferred for icons):
  ```bash
  python3 <plugin_root>/scripts/platforms/android-compose/svg_to_vector.py \
    <out>/HTML_Analysis/Assets/svg --out <out>/Application/app/src/main/res/drawable [--force] [--report <json>]
  ```
  Supports path/circle/ellipse/rect/line/polyline/polygon/g, fill/stroke/stroke-width/linecap/
  linejoin/miterlimit/opacity/fill-opacity/stroke-opacity/fill-rule, inline `style=""`, simple
  `clip-path`, and transforms (translate/scale/rotate/matrix without skew) as VectorDrawable groups.
  It refuses files using text, masks, filters, gradients, images, patterns, `<use>` or `<style>`
  (listed in its report) and suggests a PNG fallback; `--force` writes a best-effort version
  (gradients flattened to their average colour) for you to check. Android Studio's *Resource
  Manager → Import Drawables* / *Vector Asset* is the GUI alternative and also handles gradients.
  Monochrome icons (one colour) are reported as `tintable`: draw them with
  `Icon(painterResource(R.drawable.ic_x), contentDescription, tint = AppTheme.colors.x)`. Multi-colour
  illustrations use `Image(painterResource(...), contentDescription, contentScale = ...)`.
- **Raster**: `foo@3x.png` → `res/drawable-xxhdpi/foo.png`, `@2x` → `drawable-xhdpi`, 1x →
  `drawable-mdpi`; a single large image that must not be rescaled → `drawable-nodpi`. Names
  lowercase `[a-z0-9_]`, unique across all `res/drawable*` folders (no extension clash between
  `foo.xml` and `foo.png`). Never put non-resource files (JSON, SVG, `.gitkeep`) in `res/`.
- `object-fit: cover` → `contentScale = ContentScale.Crop` + fixed size + `clip(shape)`;
  `contain` → `ContentScale.Fit`.
- Remote images: Coil `AsyncImage(model = url, ...)` (enable the Coil dependencies first, with consent).

## 8. Navigation

- Type-safe routes: `@Serializable data object LoginRoute`, `@Serializable data class HomeRoute(val userId: String, ...)`;
  `composable<HomeRoute> { entry -> entry.toRoute<HomeRoute>() }`. Pass ids and small values only.
- One `NavHost` in `navigation/AppNavHost.kt`. Screens receive lambdas (`onLoggedIn`, `onTransfer`),
  never the `NavController`.
- Push (`navigate(route)`), replace a flow (`navigate(route) { popUpTo<LoginRoute> { inclusive = true } }`),
  back (`popBackStack()`), tabs (a nested `NavHost` or `NavigationBar` + state; save/restore with
  `navigate(route) { popUpTo(start) { saveState = true }; launchSingleTop = true; restoreState = true }`).
- Sheets: `ModalBottomSheet` driven by app-level `AppSheet` state in `AppNavHost`, with
  `rememberModalBottomSheetState(skipPartiallyExpanded = true)` for content-height sheets; close
  with `sheetState.hide()` then clear the state (keeps the slide-down animation). Sheet radius and
  colour from tokens; match the HTML backdrop with `scrimColor`.
- Dialogs: `AlertDialog` / `Dialog` styled with tokens. Toasts: `LocalSnackbarHostState`.
- System back: Android has a back gesture the HTML lacks. Back pops the stack; on the start screen it
  leaves the app. Use `BackHandler` only where the HTML defines a back behaviour (e.g. closing a step).
- `start_route` extra: `routeForLaunchValue()` maps every screen in `Navigation_Flow.md` to a route
  with mock-consistent sample arguments; `AppNavHost` uses it as the start destination (debug only).

## 9. Accessibility and test ids

- Every interactive element and every asserted text: `Modifier.testTag("<screen>.<element>")`
  (`login.email`, `login.submit`, `home.greeting`). Components that need sub-ids take a `testTag`
  parameter (`AppTextField` → `.reveal`, `.error`).
- `AppRoot` sets `Modifier.semantics { testTagsAsResourceId = true }` so tags become resource ids
  for UI Automator, `adb shell uiautomator dump` and screenshot tools. **Dialogs and
  `ModalBottomSheet` are separate windows**: set the same semantics on their content root if UI
  Automator must see tags inside them (Compose tests see them either way).
- `contentDescription` for icons that act as buttons (copy from the HTML `aria-label`/title);
  `null` for decorative images. Touch targets ≥ 48 dp where the HTML allows (`minimumInteractiveComponentSize()`).

## 10. Launch / debug options

| iOS launch argument | Android Intent extra | Type | Effect |
|---|---|---|---|
| `-use-mock-api` | `use_mock_api` | bool (`--ez`) | `MockApiClient` reading `assets/mockdata/` |
| `-api-base-url <url>` | `api_base_url` | string (`--es`) | `HttpApiClient` against that URL |
| `-mock-scenario a=b` | `mock_scenario` | string `a=b[,c=d]` | load `a__b.json` instead of `a.json` |
| `-ui-testing` | `ui_testing` | bool | in-memory token store and theme prefs |
| `-start-route home` | `start_route` | string | open directly on that route |

Parsed once by `LaunchOptions.from(intent)` in `MainActivity`, honoured only when `BuildConfig.DEBUG`.
Build-time defaults: `buildConfigField` `USE_MOCK_API` and `API_BASE_URL` in `app/build.gradle.kts`.

```bash
adb shell am start -S -W -n <pkg>/.MainActivity --ez use_mock_api true --ez ui_testing true \
  --es start_route home --es mock_scenario auth_login=invalid_credentials
```
(`-S` force-stops first so the new extras rebuild the container; `-n <pkg>/.MainActivity` assumes
`MainActivity` is in the root package and `applicationId == namespace`, as created.)

Instrumented tests: `ActivityScenario.launch<MainActivity>(Intent(context, MainActivity::class.java).putExtra(...))`
with `createEmptyComposeRule()` (see `LoginFlowTest` in `mvvm.md`). `MainApplication.container()`
rebuilds the container when the options change, so tests with different scenarios can share a process.

## 11. Build, run, test

```bash
cd <out>/Application
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
./gradlew assembleDebug                       # → app/build/outputs/apk/debug/app-debug.apk
./gradlew testDebugUnitTest                   # JVM tests → app/build/reports/tests/testDebugUnitTest/index.html
                                              #   (JUnit XML: app/build/test-results/testDebugUnitTest/)
~/Library/Android/sdk/emulator/emulator -avd Pixel_7 -no-snapshot-save -no-boot-anim &
adb wait-for-device; until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1 ]; do sleep 2; done
adb devices                                   # emulator-5554
./gradlew connectedDebugAndroidTest           # → app/build/reports/androidTests/connected/debug/index.html
                                              #   (XML: app/build/outputs/androidTest-results/connected/debug/)
./gradlew connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=<pkg>.LoginFlowTest
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell am start -S -n <pkg>/.MainActivity --ez use_mock_api true
adb logcat -d *:E | tail -50                  # crashes
```
- Several devices attached: `ANDROID_SERIAL=emulator-5554 ./gradlew connectedDebugAndroidTest`.
- The Pixel_7 AVD on this machine runs an Android 17 (API 37, 16 KB page) image; the app targets 36
  and runs there. Note the device API in `Test_Report.md`.
- Disable animations for stable UI tests (`testOptions.animationsDisabled = true` is set; on the
  emulator you can also set the three `*_animation_scale` settings to 0).
- Phase 5 equivalents: unit tests = `src/test` (JUnit4 + Turbine + fakes), UI tests = `src/androidTest`
  (Compose test rule). Rules from `test-generation` apply: no `Thread.sleep`, always
  `composeRule.waitUntil { ... }`, one behaviour per test, story/AC id in a comment.

## 12. Screenshots for visual QA (Phase 6)

```bash
python3 <plugin_root>/scripts/platforms/android-compose/capture_screens.py --serial emulator-5554 \
  --package <pkg> --apk app/build/outputs/apk/debug/app-debug.apk \
  --routes <out>/Visual_QA/routes.json --out <out>/Visual_QA/round_<n> --root <out> --width 393 --match-dp-width
```
`routes.json` is the iOS format; `args` are `am start` arguments:
```json
[
  {"name": "02_login__initial", "route": null, "html": "HTML_Analysis/Screenshots/Login/02_login__initial.png"},
  {"name": "05_home__empty", "route": "home", "args": ["--es", "mock_scenario", "accounts=empty"],
   "html": "HTML_Analysis/Screenshots/Home/05_home__empty.png"}
]
```
It force-starts each route with `use_mock_api` and `ui_testing`, waits, grabs
`adb exec-out screencap -p`, scales to `--width` with `sips`, enables SystemUI demo mode (clock
09:41, full battery) and writes `comparison.html` + `captures.json` like the iOS script.

States a route cannot reach (open sheets, validation errors, scrolled positions) come from an
instrumented "screenshot tour":
```kotlin
val bitmap = InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot()  // full screen
val dir = InstrumentationRegistry.getInstrumentation().targetContext.getExternalFilesDir("tour")!!
File(dir, "07_home__transfer_sheet.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
```
then `adb pull /sdcard/Android/data/<pkg>/files/tour <out>/Visual_QA/round_<n>/tour` and scale with
`sips --resampleWidth 393`. (`composeRule.onRoot().captureToImage()` captures only the Compose
content, without system bars and without sheets in other windows.)

## 13. Fidelity notes and Compose pitfalls

- **Edge to edge**: content draws behind the status and navigation bars. Backgrounds go full-bleed;
  content uses `safeDrawingPadding()` (or `windowInsetsPadding` per edge). Fixed HTML headers/footers
  → `Scaffold(topBar, bottomBar)` or a `Column` with `statusBarsPadding()`/`navigationBarsPadding()`.
  The HTML has no status bar: document the top-inset difference instead of hiding the status bar.
- **Keyboard**: `android:windowSoftInputMode="adjustResize"` + `imePadding()` on scrolling forms.
- **Modifier order matters**: `background` before `padding` = padded content on a filled box;
  `clickable` before `padding` = the whole box is the touch target. `clip(shape)` before `background`
  for rounded ripples/backgrounds.
- **Borders**: CSS `border` is inside the box with `box-sizing: border-box`; `Modifier.border` draws
  inside the bounds too, so sizes match. Shadows: `Modifier.shadow(elevation, shape)` approximates CSS
  `box-shadow`; for exact offset/blur/colour use `drawBehind` with a blurred paint, and compare visually.
- **Text fields**: Material `OutlinedTextField` enforces 56 dp height and its own paddings. Use
  `BasicTextField` + `decorationBox` (as `AppTextField`) to match the HTML.
- **Ripples**: the HTML has none; components use `indication = null` with a pressed state that matches
  the CSS `:active` style. Keep ripples only where the design has them.
- **Lists**: `LazyColumn` with `key = { it.id }`; sticky headers → `stickyHeader {}`; horizontal
  carousels → `LazyRow` + `rememberSnapFlingBehavior` (or `HorizontalPager`).
- **State**: hoist state; stateless `XxxContent(state, callbacks)` for previews/tests.
  `rememberSaveable` for UI-only state that must survive rotation and process death.
- **Recomposition**: no work in composable bodies (formatting, parsing, sorting) without `remember`;
  pass lambdas, not view models, to leaf composables; keep UI state classes immutable.
- **Coroutines**: never `GlobalScope`; `viewModelScope` in view models, `rememberCoroutineScope()`
  for UI events. Never catch `CancellationException` silently.
- **Previews**: `@Preview(widthDp = 393, heightDp = 852)` for every screen with mock state, wrapped
  in `AppTheme`; add `uiMode = UI_MODE_NIGHT_YES` previews when a dark theme exists.
- **Cleartext**: the debug manifest allows `http://` so `api_base_url=http://10.0.2.2:<port>/`
  reaches a server on the Mac from the emulator. Release stays HTTPS-only.
- **R8**: release is not minified by default. If enabled, keep `@Serializable` classes and routes.
- **Do not invent**: same rule as iOS. Gaps left open keep the HTML behaviour plus `// TODO(UX-xx)`.

## Known risks (not yet build-verified)

- Exact artifact versions are from the pin table above; if one fails to resolve on the first build,
  pick the nearest existing patch version and update this file and `create_project.py` together.
- `LineHeightStyle`, `testTagsAsResourceId`, `ModalBottomSheet` opt-ins: the templates opt in where
  APIs were experimental in older Compose versions; if Compose reports an API as experimental at
  compile time, add `@OptIn(...)` for the named annotation.
- `KeyboardOptions(autoCorrectEnabled = ...)` needs foundation 1.7+ (BOM 2025.08.00 has 1.9).
- Espresso/Compose tests on the API 37 preview-era image: if instrumentation fails to start, run on
  an API 35/36 image and report it as infrastructure, not as a test failure.
