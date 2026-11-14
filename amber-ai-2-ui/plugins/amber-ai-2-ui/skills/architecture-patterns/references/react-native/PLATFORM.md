# React Native platform (TypeScript, iOS + Android)

> Templates written without a build; verified on first project build (v2.0.0).
> Version pins below were cross-checked against a working RN 0.84.0 project lockfile and the
> local npm cache on the authoring Mac. Offline checks done so far: for `zustand`, `mvvm-hooks`
> and `clean`, the overlay output passed `tsc --noEmit` and all jest/RNTL tests (including the
> full-App smoke test) against existing RN 0.84 / React Navigation 7 / RNTL 13.3.3 modules.
> Not yet checked: `redux-toolkit` types (RTK/react-redux were not available offline), the Babel
> module-resolver and Metro SVG configs, Metro bundling, pods, both native builds, the
> launch-argument patches and Maestro. Treat the first `tsc --noEmit`, `npm test`, `run-ios` and
> `run-android` of a new project as the verification step, and fix the reference if something is wrong.

Read this file first, then `shared-foundation.md`, then exactly one architecture file:

| `state.inputs.architecture` | Reference | Feature root | State owner | Navigation owner |
|---|---|---|---|---|
| `redux-toolkit` | `redux-toolkit.md` | `src/features/<feature>/{screens,components,state}` | slices + `createAppAsyncThunk`, services as thunk `extra` | `RootNavigator`; screens navigate when a status changes |
| `zustand` | `zustand.md` | `src/features/<feature>/{screens,components,store}` | one vanilla store per screen (`create<F>Store(deps)`) + `useSessionStore` | same |
| `mvvm-hooks` | `mvvm-hooks.md` | `src/features/<feature>/{screens,components,viewmodels}` | `use<F>ViewModel(deps)` custom hooks | same |
| `clean` | `clean.md` | `src/presentation/<feature>/{screens,viewmodels}` + `src/domain` + `src/data` + `src/di` | view-model hooks over use cases | same |

## Why bare React Native CLI (not Expo)

- The plugin's QA contract needs **native launch arguments / intent extras** (`-start-route`,
  `-use-mock-api`, …) read before the first render. In the bare template that is a 5-line
  change in `AppDelegate.swift` and `MainActivity.kt`. In Expo it needs a config plugin and
  prebuild, i.e. the bare project anyway.
- The Swift flow (`capture_sim_screens.py`, `xcodebuild`, simulator UDIDs) works unchanged on the
  generated `ios/` workspace. No EAS account, no cloud builds, no Expo Go limits on native modules.
- Teams that inherit the code get a standard RN CLI project (`ios/`, `android/`, Podfile, Gradle).
  Expo can still be adopted later (`npx install-expo-modules`) if they want its modules.

## Pinned versions

The template defines React Native, React, Babel, Metro, ESLint, Prettier and Jest. The overlay
(`create_project.py`) adds the rest. All pins are exact (no `^`), so two agents get the same tree.

| Package | Pin | Notes |
|---|---|---|
| `@react-native-community/cli` (init only) | `20.1.3` | `npx @react-native-community/cli@20.1.3 init` |
| `react-native` | `0.84.0` | New Architecture is always on; Hermes is the default engine |
| `react` / `react-test-renderer` | `19.2.3` | must equal each other |
| `typescript` | `5.9.3` | the template's `@react-native/typescript-config@0.84.0` |
| `@react-navigation/native` | `7.3.3` | |
| `@react-navigation/native-stack` | `7.17.5` | also gives the bottom sheet (`presentation: 'formSheet'`) |
| `@react-navigation/bottom-tabs` | `7.18.2` | |
| `react-native-screens` | `4.25.2` | |
| `react-native-safe-area-context` | `5.8.0` | |
| `react-native-svg` | `15.15.5` | |
| `react-native-svg-transformer` (dev) | `1.5.3` | |
| `react-native-keychain` | `10.0.0` | access token storage |
| `@react-native-async-storage/async-storage` | `2.2.0` | theme override and non-secret prefs only |
| `@reduxjs/toolkit` / `react-redux` | `2.8.2` / `9.2.0` | only for `redux-toolkit` |
| `zustand` | `5.0.14` | only for `zustand` |
| `@testing-library/react-native` (dev) | `13.3.3` | with Jest `29.7.0` from the template |
| `babel-plugin-module-resolver` (dev) | `5.0.2` | makes `@/…` imports work in Metro and Jest |
| `react-native-asset` (dev) | `2.3.0` | links fonts into `ios/` and `android/` |
| Maestro CLI (e2e, not an npm package) | `1.39.13` | see *E2E* below; record the installed version in the README |

Decided **against**, and why:
- `react-native-config`: needs Gradle and Xcode build-phase edits per flavor. Build-time defaults
  live in `src/app/config.ts`; runtime switches come from launch arguments (below).
- `react-native-launch-arguments`: a native dependency whose New Architecture support we could
  not verify offline. The same result needs only the root component's **initial properties**,
  a stable public API in both `RCTReactNativeFactory` (iOS) and `ReactActivityDelegate` (Android).
- `@gorhom/bottom-sheet`: pulls in Reanimated 4, react-native-worklets and Gesture Handler (three
  native modules plus a Babel plugin). Native-stack `formSheet` gives native detents on both
  platforms with what we already ship. Use RN `Modal` for a custom sheet that `formSheet` cannot
  draw (custom backdrop colour, sheet that is not attached to the bottom).
- Detox: needs edits to `android/app/build.gradle`, a `DetoxTest` Java class, a test APK and a
  network security config. All are native changes we cannot verify without a build. Maestro is
  black box: no project changes, reads the same `testID`s, passes launch arguments on both platforms.

`--rn-version` on `create_project.py` accepts another version, but the library pins above were
only cross-checked against 0.84.0. With another version, check the React Navigation / Screens /
SVG compatibility tables before installing.

## Project creation (Phase 3)

Every step that downloads needs the user's consent first. Ask once, listing all four commands and
the approximate size (≈ 450 MB `node_modules`, ≈ 300 MB `ios/Pods`, Gradle caches on first Android
build), then run them in order.

```bash
# 1. Prints the init command (does not run it) because <dir> has no package.json yet.
python3 <plugin_root>/scripts/platforms/react-native/create_project.py \
  --name ShopApp --bundle-id com.example.shop --dir <out>/Application/ShopApp \
  --arch redux-toolkit --features "Login,Home"

# 2. After consent: download the template (no dependency install yet).
cd <out>/Application && npx --yes @react-native-community/cli@20.1.3 init ShopApp \
  --version 0.84.0 --package-name com.example.shop --directory ShopApp \
  --skip-install --install-pods false --skip-git-init
#    (or re-run step 1 with --allow-network, which runs exactly this command)

# 3. Overlay: pinned deps merged into package.json, configs, src/ scaffold, tests, mock index,
#    launch-argument patch for AppDelegate.swift and MainActivity.kt. Offline, idempotent.
python3 <plugin_root>/scripts/platforms/react-native/create_project.py \
  --name ShopApp --bundle-id com.example.shop --dir <out>/Application/ShopApp \
  --arch redux-toolkit --features "Login,Home"

# 4. After consent: install.
cd <out>/Application/ShopApp && npm install
cd ios && LANG=en_US.UTF-8 pod install && cd ..     # CocoaPods 1.16 is installed globally
npx react-native-asset                              # after fonts are in assets/fonts
npx tsc --noEmit && npm test                        # first verification
```

- Project names: letters and digits only, starting with a letter (`ShopApp`). The init command
  refuses reserved names such as `React` or `Test`.
- `--package-name` sets the Android `applicationId`/namespace and the iOS bundle identifier. The
  overlay prints both afterwards; if they differ from `--bundle-id`, change them in Xcode (Signing
  & Capabilities) and in `android/app/build.gradle`, never by rewriting `project.pbxproj` with a script.
- The overlay never overwrites user files. It replaces a config file only while it is still the
  untouched template (`App.tsx`, `babel.config.js`, `metro.config.js`, `jest.config.js`) and
  prints a manual merge note otherwise. New files are written only when missing. Run it again any
  time; it reports what it skipped.

### Existing React Native project

Do not run the overlay blindly. Read `package.json`, the lockfile, `babel.config.js`,
`metro.config.js`, `tsconfig.json`, `index.js`, `App.tsx`, the folder tree, 2–3 features, the
navigation root, theme files and API layer, then write `Documentation/Existing_Project_Analysis.md`
(their `axios` instance = our `ApiClient`, their `colors.ts` = our tokens, …). Run the overlay with
`--dry-run` to see what it would add, and ask before adding any dependency. Existing conventions win.

## Folder layout

Common to every architecture (the architecture adds its own folders):

```
ShopApp/
├── App.tsx                    re-exports src/app/App (the template file is replaced)
├── index.js                   template: AppRegistry.registerComponent(appName, () => App)
├── babel.config.js            RN preset + module-resolver ('@' → ./src)
├── metro.config.js            svg transformer
├── jest.config.js  jest.setup.js  __mocks__/svgMock.js
├── react-native.config.js     assets: ['./assets/fonts/']
├── tsconfig.json              extends @react-native/typescript-config, paths '@/*'
├── assets/fonts/              <PostScriptName>.ttf (linked with react-native-asset)
├── assets/icons/              *.svg (imported as components)
├── src/
│   ├── app/                   App.tsx, AppProviders.tsx, config.ts, launchOptions.ts, dependencies
│   ├── core/network/          Endpoint, ApiError, ApiClient, FetchApiClient, MockApiClient, AppEnvironment
│   ├── core/storage/          TokenStore (Keychain / in-memory)
│   ├── core/utils/            validators
│   ├── design-system/theme/   colors, typography, spacing, ThemeProvider
│   ├── design-system/components/  AppText, PrimaryButton, AppTextField, Toast, …
│   ├── navigation/            types.ts, RootNavigator.tsx, startRoute.ts
│   ├── mockdata/              *.json + index.ts (generated, static import map)
│   └── types/svg.d.ts
├── __tests__/                 *.test.ts(x) (jest); doubles in __tests__/doubles/*.ts
└── e2e/                       Maestro flows *.yaml
```

Feature folders are kebab-case of the inventory group (`Login` → `login`, `OrderHistory` →
`order-history`). Components are PascalCase files (`LoginScreen.tsx`); hooks, stores and
utilities are camelCase (`useLoginViewModel.ts`, `loginSlice.ts`). One exported component or hook
per file.

## Architecture-independent rules

- TypeScript `strict`. No `any` in feature code (use `unknown` + a guard). No `// @ts-ignore`.
- Function components and hooks only. Styles via `StyleSheet.create` inside a `makeStyles(theme)`
  function memoised with `useMemo`, so light/dark tokens apply. No inline hex in feature code.
- Dependencies (services, use cases, token store) are created once in `src/app/` and injected
  (context, thunk `extra`, store factory argument). No module-level singletons except the parsed
  launch options and the generated mock index.
- Mock vs live is decided only in `AppEnvironment`. Feature code never checks which one is active.
- Every interactive element and asserted text gets `testID="<screen>.<element>"` and an
  `accessibilityLabel` with the visible copy (or the icon's meaning). Text inputs also get
  `accessibilityHint` only when the design shows helper text.
- Copy (titles, labels, errors) is verbatim from the HTML. API error messages from the API report
  or proposed spec win over generic ones.
- Async work catches every error and turns it into screen state. No unhandled promise rejections.
- No `console.log` left in feature code. `__DEV__` checks only in `src/app/`.

## Theming

Tokens come from `Design_System.md`: one `ColorTokens` object for light and one for dark (when the
HTML has no dark theme, `dark` = `light` and the override is hidden). `ThemeProvider` resolves the
scheme from `useColorScheme()` and a persisted override (`'system' | 'light' | 'dark'` in
AsyncStorage under `theme.override`) and exposes `useAppTheme()` → `{ colors, text, spacing,
radius, scheme, override, setOverride }`. The navigation theme passed to `NavigationContainer` is
derived from the same tokens, so headers, tab bars and sheet backgrounds match. Status bar style
follows the scheme (`<StatusBar barStyle>`). Code in `shared-foundation.md`.

## Typography

- **CSS px → dp (Android) / pt (iOS) 1:1** when the HTML viewport width equals the device width.
  `fontSize`, `lineHeight`, `letterSpacing`, padding, radii: copy the measured numbers.
- **Custom fonts**: TTF/OTF only (convert or ask before downloading WOFF/Google Fonts files).
  Rename each file to its **PostScript name** (`python3 <plugin_root>/scripts/font_names.py
  assets/fonts/*`), e.g. `Inter-SemiBold.ttf`. Then the same `fontFamily: 'Inter-SemiBold'` works
  on both platforms: iOS looks fonts up by PostScript name, Android by file name.
  `react-native.config.js` has `assets: ['./assets/fonts/']`; run `npx react-native-asset` after
  adding or removing a font (it edits `Info.plist` `UIAppFonts`, the Xcode resources phase and
  copies to `android/app/src/main/assets/fonts`). Rebuild both apps afterwards; Metro reload is not enough.
- With a custom font, **do not set `fontWeight`** (Android may synthesise bold or fall back to
  Roboto). Pick the weight through the font file. With the system font, `fontWeight` is fine.
- `lineHeight` is absolute in RN (CSS `line-height: 1.5` on 16px → `lineHeight: 24`). iOS places
  the extra leading above the glyphs, Android splits it; check multi-line text in visual QA.
  `letterSpacing` is in px/pt like CSS (`0.02em` on 14px → `0.28`). `text-transform: uppercase`
  → `textTransform: 'uppercase'`.
- `allowFontScaling` stays on (accessibility). Visual QA runs at the default text size.
  For fixed chrome that the design cannot grow (tab labels), cap with `maxFontSizeMultiplier={1.2}`.
- Android adds font padding: set `includeFontPadding: false` and `textAlignVertical: 'center'` in
  the base text style so heights match iOS and the HTML.

## Assets

- **SVG icons** become components through `react-native-svg-transformer`:
  import through the `@assets` alias (`import EyeIcon from '@assets/icons/eye.svg'`; the overlay
  configures it in Babel, Jest and `tsconfig.json`, and `src/types/svg.d.ts` types it) and render
  `<EyeIcon width={20} height={20} color={colors.textSecondary} />`. Replace hard-coded
  `fill="#…"`/`stroke="#…"` with `currentColor` in the SVG file so the `color` prop tints it.
- `react-native-svg` does **not** support: CSS `<style>` blocks with selectors (inline them),
  `filter`/`feGaussianBlur`/drop shadows, `foreignObject`, `mask-type: alpha`, SMIL animation,
  `mix-blend-mode`, and text with web fonts. `import_assets.py` prints warnings for these; redraw
  or export a PNG instead.
- **Bitmaps**: `assets/images/<name>.png` plus `@2x`/`@3x` files; `require('@assets/images/hero.png')`
  (static strings only). `object-fit: cover` → `resizeMode="cover"` with explicit width/height.
- **Gradients**: no core gradient. Draw CSS gradients with `react-native-svg`
  (`<Svg><Defs><LinearGradient …/></Defs><Rect fill="url(#g)"/></Svg>`) behind the content; the
  `GradientBackground` helper in `shared-foundation.md` converts the CSS angle.
- **Shadows**: iOS `shadowColor/Offset/Opacity/Radius`; Android `elevation` (colour only on API 28+
  via `shadowColor`). RN 0.76+ also supports `boxShadow: '0 4px 12px rgba(0,0,0,0.08)'` on both
  platforms with the New Architecture; prefer it because it copies the CSS value 1:1.

## Navigation

- One `RootStackParamList` in `src/navigation/types.ts`; one `RootNavigator` with a native stack.
  A tab bar in the design → `MainTabs` (bottom tabs) as one stack screen; each tab that pushes
  gets its own nested native stack only when needed.
- **Sheets**: a stack screen with `presentation: 'formSheet'`, `sheetAllowedDetents` from the
  HTML sheet height (`sheetHeightPx / screenHeightPx`, or `'fitToContents'`), `sheetCornerRadius`
  from the measured radius, `sheetGrabberVisible` when the HTML shows a handle (iOS only; draw it
  yourself on Android). Android supports at most three detents.
- **Modal dialogs / custom sheets**: RN `Modal` with `transparent` + `animationType="fade"` and
  your own backdrop, for designs that `formSheet` cannot match.
- **Login → Home**: `navigation.replace('Home', { user })` so Back does not return to Login.
- **Visual QA entry points**: `startRoute.ts` maps every `-start-route` value to an initial
  navigation state (stack routes underneath included, e.g. `transfer` = Home + Transfer sheet).

```tsx
// File: src/navigation/MainTabs.tsx (only when the design has a tab bar)
import React from 'react';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import type { MainTabParamList } from './types';
import { HomeScreen } from '@/features/home/screens/HomeScreen';
import { useAppTheme } from '@/design-system/theme/ThemeProvider';

const Tab = createBottomTabNavigator<MainTabParamList>();

export function MainTabs() {
  const { colors, text } = useAppTheme();
  return (
    <Tab.Navigator
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textSecondary,
        tabBarStyle: { backgroundColor: colors.surface, borderTopColor: colors.border },
        tabBarLabelStyle: text.caption,
      }}>
      <Tab.Screen name="HomeTab" component={HomeScreen} options={{ title: 'Home', tabBarButtonTestID: 'tabs.home' }} />
    </Tab.Navigator>
  );
}
```

## Test IDs

`testID` maps to `accessibilityIdentifier` on iOS and to the view's resource id / test tag on
Android; Maestro (`id:`), RNTL (`getByTestId`) and `capture_sim_screens.py` tours all use it.
Convention identical to SwiftUI: `login.email`, `login.password`, `login.password.reveal`,
`login.email.error`, `login.formError`, `login.submit`, `home.greeting`, `home.transfer`,
`transfer.title`, `tabs.home`. Put `testID` on the `TextInput` itself (not its wrapper) and on the
`Pressable`, not on the `Text` inside it. A `Text` that must be asserted gets its own `testID`.

## Debug and test options (launch arguments)

| Option | iOS launch argument | Android intent extra | JS (`LaunchOptions`) |
|---|---|---|---|
| USE_MOCK_API | `-use-mock-api` | `--es use-mock-api true` | `useMockApi: boolean` |
| API_BASE_URL | `-api-base-url https://…` | `--es api-base-url https://…` | `apiBaseUrl?: string` |
| MOCK_SCENARIO | `-mock-scenario auth_login=invalid_credentials` (repeatable) | `--es mock-scenario "auth_login=invalid_credentials,accounts=empty"` | `mockScenarios: Record<string,string>` |
| UI_TESTING | `-ui-testing` | `--es ui-testing true` | `uiTesting: boolean` (in-memory token store, LogBox off, no animations where we control them) |
| START_ROUTE | `-start-route home` | `--es start-route home` | `startRoute?: string` (honoured when `__DEV__` or `uiTesting`) |

How they reach JS: the overlay patches the two template entry files (idempotent, marked
`AmberLaunchArgs`).

- **iOS** `ios/<Name>/AppDelegate.swift`: `factory.startReactNative(withModuleName:in:initialProperties:launchOptions:)`
  with `initialProperties: ["launchArgs": AmberLaunchArgs.fromProcess()]`. `fromProcess()`
  reads `ProcessInfo.processInfo.arguments`, keeps only the five keys above; a key followed by
  another `-flag` (or nothing) means `"true"`; repeated `-mock-scenario` values are joined with `,`.
- **Android** `MainActivity.kt`: `createReactActivityDelegate()` returns
  `object : DefaultReactActivityDelegate(…) { override fun getLaunchOptions() = AmberLaunchArgs.fromIntent(this@MainActivity.intent) }`;
  `AmberLaunchArgs.kt` (new file next to `MainActivity.kt`) copies the five extras as strings
  (`--es` and `--ez` both work) into a `launchArgs` bundle.
- **JS**: the root component receives `props.launchArgs`; `App.tsx` parses it once with
  `parseLaunchOptions()` before building dependencies.

If the overlay cannot find the template code (an existing or modified project), it prints the
exact snippet to add by hand. Without the patch everything still works; only launch arguments are
ignored and `config.ts` defaults apply.

Gotchas: Android `MainActivity` uses `launchMode="singleTask"`, so always start with
`am start -S` (force-stop first) or the old intent is kept. Extras are only read at cold start.

## Commands

```bash
npx react-native start                          # Metro (run in background for debug builds)
npx react-native run-ios --simulator "iPhone 17 Pro"   # or --udid <UDID>
npx react-native run-android                    # boots nothing: start the AVD first
emulator -avd Pixel_7 -no-snapshot-save &       # Android SDK emulator
npx tsc --noEmit                                # type check (fast; run after every batch)
npm test                                        # jest + RNTL
npm test -- --coverage
maestro test e2e/                               # all flows on the booted simulator/emulator
maestro test e2e/login_valid.yaml --device <UDID|emulator-5554>
```

Pass launch arguments from the CLI when debugging:
`xcrun simctl launch --terminate-running-process <UDID> com.example.shop -use-mock-api -start-route home`
and `adb shell am start -S -n com.example.shop/.MainActivity --es use-mock-api true --es start-route home`.

Release builds embed the JS bundle (no Metro, no LogBox, no dev menu) and are what visual QA
should capture:

```bash
# iOS simulator .app (Release; bundle built by the "Bundle React Native code" phase)
xcodebuild -workspace ios/ShopApp.xcworkspace -scheme ShopApp -configuration Release \
  -destination 'id=<UDID>' -derivedDataPath ios/build build
#   → ios/build/Build/Products/Release-iphonesimulator/ShopApp.app
# Android debug-signed release APK
cd android && ./gradlew assembleRelease && cd ..
#   → android/app/build/outputs/apk/release/app-release.apk  (template signs release with the debug key)
adb install -r android/app/build/outputs/apk/release/app-release.apk
```

## E2E: Maestro (chosen over Detox)

Install (download, ask first; needs Java 17, which is installed at `/opt/homebrew/opt/openjdk@17`):
`curl -Ls "https://get.maestro.mobile.dev" | MAESTRO_VERSION=1.39.13 bash`. If that version
is unavailable, install the current one and write the version into the README and
`Test_Report.md`. Flows live in `e2e/*.yaml`, one behaviour per flow, story/AC in a comment.
`launchApp.arguments` become launch arguments on iOS and string intent extras on Android, so the
same `use-mock-api`, `ui-testing`, `mock-scenario` keys work on both. Selectors use `id:` (= testID).
Maestro waits for elements automatically (`extendedWaitUntil` for long loads); never add sleeps.
Report results from `maestro test --format junit --output <out>/.build/maestro.xml e2e/`.

## Screenshot capture for visual QA

**iOS** reuses the Swift script unchanged (same `-start-route` contract, same `routes.json`):

```bash
python3 <plugin_root>/scripts/capture_sim_screens.py --udid <UDID> --bundle-id com.example.shop \
  --app ios/build/Build/Products/Release-iphonesimulator/ShopApp.app \
  --routes <out>/Visual_QA/routes.json --out <out>/Visual_QA/round_1 --root <out> --wait 3.5
```

Use `--wait 3.5` or more: a cold RN start (Hermes bytecode load + first render + mock latency)
is slower than SwiftUI. Capture a Release build; a Debug build needs Metro running and may show
the LogBox banner (the app hides it when `-ui-testing` is passed, but the dev "Loading from Metro"
banner can still appear).

**Android** (no script; same names, same routes file, one loop):

```bash
PKG=com.example.shop; OUT=<out>/Visual_QA/round_1/android; mkdir -p "$OUT"
adb shell settings put global window_animation_scale 0; adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell cmd uimode night no                                # light mode unless the state needs dark
python3 - "$OUT" <out>/Visual_QA/routes.json <<'EOF' > /tmp/rn_routes.sh
import json, shlex, sys
out, routes = sys.argv[1], json.load(open(sys.argv[2]))
for r in routes:
    extras = ["--es", "use-mock-api", "true", "--es", "ui-testing", "true"]
    if r.get("route"): extras += ["--es", "start-route", r["route"]]
    args = r.get("args", [])
    scen = [args[i + 1] for i, a in enumerate(args) if a == "-mock-scenario" and i + 1 < len(args)]
    if scen: extras += ["--es", "mock-scenario", ",".join(scen)]
    print("adb shell am start -S -W -n com.example.shop/.MainActivity " + " ".join(shlex.quote(e) for e in extras))
    print("sleep %s" % r.get("wait", 3.5))
    print("adb exec-out screencap -p > %s" % shlex.quote("%s/%s.png" % (out, r["name"])))
    print("sips --resampleWidth 393 %s >/dev/null" % shlex.quote("%s/%s.png" % (out, r["name"])))
EOF
bash /tmp/rn_routes.sh
```

(Write the generated shell file into the run's scratch folder rather than `/tmp` when one exists.)
Pixel 7 is 1080×2400 px at 420 dpi ≈ **411×914 dp**, wider than a 393-pt HTML viewport. Either
compare after scaling (expect ~4.6 % larger text relative to width) or create an AVD whose width
is the HTML viewport (`avdmanager create avd … -d pixel_7` then set `hw.lcd.density` so that
`1080 / (density/160) = 393` → density 440). Record the device and density in `Visual_Comparison.md`.

## Fidelity notes

- Layout uses flexbox like the HTML: `flexDirection` defaults to `column`, `alignItems` to
  `stretch`, no margin collapsing, no `%` in `gap`. `gap`, `rowGap`, `columnGap` are supported.
- Safe areas: `SafeAreaView` from `react-native-safe-area-context` (never the core one) with
  explicit `edges`. Backgrounds extend under the bars by colouring the screen root.
- Fixed headers/footers: put them outside the `ScrollView`. Sticky section headers:
  `stickyHeaderIndices` or `SectionList` `stickySectionHeadersEnabled`.
- Lists: `FlatList` for anything that can exceed one screen; `keyExtractor` from ids.
- Keyboard: wrap forms in `KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}`
  plus `ScrollView keyboardShouldPersistTaps="handled"`; Android relies on `adjustResize` (template default).
- Borders: `StyleSheet.hairlineWidth` only where the HTML uses 0.5px; otherwise the measured px.
- Pressed states: `Pressable` with `style={({ pressed }) => …}` copying the HTML `:active` style;
  `android_ripple` only when the design has no pressed style of its own.

## RN pitfalls

- **Metro cache**: after changing `babel.config.js`, `metro.config.js`, aliases or the SVG
  setup, restart with `npx react-native start --reset-cache`. Stale caches show as
  "Unable to resolve module @/…" or SVGs rendering as numbers.
- **Mock index**: Metro bundles only static `require`/`import` strings. After adding a JSON file to
  `src/mockdata/`, run `python3 <plugin_root>/scripts/platforms/react-native/gen_mock_index.py src/mockdata`.
  A file missing from `index.ts` throws `mockNotFound` at runtime.
- **Pods**: after adding any native package, `cd ios && pod install`. "No bundle URL present" =
  Metro is not running (Debug). "Multiple commands produce …" after font linking = a font in
  both `assets/fonts` and the Xcode project twice; remove the duplicate reference in Xcode.
  The CocoaPods UTF-8 warning is fixed with `LANG=en_US.UTF-8`.
- **New Architecture** (always on since 0.82): libraries must support Fabric/TurboModules. Check
  a library's README before proposing it. Do not touch native modules at module top level in
  `index.js` (the runtime is not ready yet); call them inside effects.
- **Hermes**: `Date` parses ISO 8601 only (no `"2024-01-05 10:00"` without `T`). `Intl` is
  available but locale data is limited; format currency with `Intl.NumberFormat` and check on
  device. No `eval`/`new Function`.
- **Gradle**: first Android build downloads ≈ 1 GB (consent!). `JAVA_HOME` must be JDK 17. Use
  `10.0.2.2` instead of `localhost` for a live API on the emulator; HTTP (not HTTPS) URLs need
  cleartext traffic, which the template enables only for debug.
- **Jest**: native modules must be mocked (`jest.setup.js` covers Keychain, AsyncStorage, safe
  area). ESM packages must be listed in `transformIgnorePatterns` (the overlay's list covers the
  pinned set). `jest.useFakeTimers()` + `await act(...)` for latency-driven states.
- **Xcode 26**: open `ios/<Name>.xcworkspace`, never the `.xcodeproj`. If a build fails on a pod's
  deployment target, keep the template's `min_ios_version_supported` and update the pod instead.
