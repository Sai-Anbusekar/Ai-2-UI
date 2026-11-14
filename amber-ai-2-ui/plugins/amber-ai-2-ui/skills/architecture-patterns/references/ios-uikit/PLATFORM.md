# Platform: iOS UIKit (programmatic)

> **Status:** Templates written without a build; verified on first project build (v2.0.0).
> The SwiftUI references (`../ios-swiftui/`) are compile-verified; these UIKit ones follow the same
> contracts (folders, identifiers, launch arguments, mock data) but have not been compiled yet.
> The first project that uses them must report every template fix back to the plugin.

Read order: this file → `shared-foundation.md` → the one architecture file
(`mvvm.md`, `mvvm-c.md`, `viper.md`, `clean-mvvm.md`).

## 1. Toolchain

| Item | Value |
|---|---|
| Xcode | 16 or newer (file-system-synchronized folders, objectVersion 77) |
| Deployment target | iOS 17.0 (`keyboardLayoutGuide`, `registerForTraitChanges`, sheet custom detents, UIKit `#Preview`) |
| Language | Swift 5 language mode (`SWIFT_VERSION = 5.0`); `async/await`; Combine for bindings |
| UI | UIKit, 100 % programmatic. No storyboards, no XIBs. Launch screen generated (`INFOPLIST_KEY_UILaunchScreen_Generation = YES`) |
| Dependencies | none (no SnapKit, no RxSwift) unless the existing project already uses them |
| Tests | XCTest (or Swift Testing) unit tests; XCUITest UI tests |

## 2. Create the project

```bash
python3 <plugin_root>/scripts/create_xcode_project.py --ui uikit \
  --name <Name> --bundle-id <id> --dir <out>/Application \
  [--unit-tests] [--ui-tests] [--testing xctest|swift-testing] --ios 17.0 \
  [--info-key NSCameraUsageDescription="<copy from the design or gap decisions>" ...]
python3 <plugin_root>/scripts/scaffold_architecture.py --arch <arch> \
  --sources <out>/Application/<Name> --features "<Feature1>,<Feature2>,..."
python3 <plugin_root>/scripts/import_assets.py --assets <out>/HTML_Analysis/Assets \
  --catalog <out>/Application/<Name>/Resources/Assets.xcassets --fonts <out>/Application/<Name>/Resources/Fonts
```

What `--ui uikit` generates (everything else is identical to the SwiftUI project):

| Path | Purpose |
|---|---|
| `<Name>/App/AppDelegate.swift` | `@main`; returns the scene configuration in code (`delegateClass = SceneDelegate.self`) |
| `<Name>/App/SceneDelegate.swift` | programmatic `UIWindow` with a placeholder root view controller |
| `Config/<Name>-Info.plist` | Info.plist **fragment**: `UIApplicationSceneManifest` → `UISceneDelegateClassName = $(PRODUCT_MODULE_NAME).SceneDelegate` |

How the scene manifest works with `GENERATE_INFOPLIST_FILE = YES`: the app target keeps
`GENERATE_INFOPLIST_FILE = YES` and `INFOPLIST_KEY_UIApplicationSceneManifest_Generation = YES`
and additionally gets `INFOPLIST_FILE = Config/<Name>-Info.plist`. Xcode merges the fragment into the
generated Info.plist; this is the same combination Xcode's own UIKit app template uses. The fragment
sits **outside** the synchronized `<Name>/` folder on purpose: inside it, the synchronized group
would also copy it as a bundle resource ("Multiple commands produce Info.plist"). As a second
guarantee, `AppDelegate.application(_:configurationForConnecting:options:)` names `SceneDelegate`
in code, so the window appears even if the fragment is lost or the merge changes.

`--info-key KEY=VALUE` (repeatable, works for SwiftUI too) adds `INFOPLIST_KEY_<KEY>` build
settings to the app target: privacy usage strings (`NSCameraUsageDescription`,
`NSPhotoLibraryUsageDescription`, `NSPhotoLibraryAddUsageDescription`,
`NSLocationWhenInUseUsageDescription`, `NSMicrophoneUsageDescription`, `NSFaceIDUsageDescription`,
`NSContactsUsageDescription`, …). Only keys Xcode can generate work this way; any other key
(custom URL schemes, `UIBackgroundModes`, `LSApplicationQueriesSchemes`) goes into
`Config/<Name>-Info.plist`. Re-running with `--force` rewrites only `project.pbxproj` (sources and
the Info.plist fragment are never overwritten), so add new `--info-key`s that way.

## 3. Folder layout per architecture

`scaffold_architecture.py` is run **unchanged** with the same `--arch` value: the UIKit layout uses
the same folder names. Only the contents differ (view controllers instead of SwiftUI views). The
script's `STRUCTURE.md` mentions SwiftUI; the orchestrator appends the "UIKit contents" lines
below to it. Extra folders the scaffold does not create are marked **(add)**; create them with `mkdir -p`.

Shared by every architecture:

```
<Name>/
├── App/                  AppDelegate, SceneDelegate, AppNavigationController, ThemeStore,
│                         LaunchOptions, AppDependencies (not in Clean: DI/AppContainer)
├── Core/Network/         Endpoint, APIError, APIClient, AppEnvironment, Services/ (MVVM, MVVM-C, VIPER)
├── Core/Network/Mock/    MockAPIClient
├── Core/Storage/         TokenStore
├── Core/Extensions/      UIView+Layout, UIViewController+Sheet
├── Core/Utilities/       Validators
├── DesignSystem/Tokens/  UIColor+Hex, AppColors (+Spacing, Radius), AppEffects, AppTypography
├── DesignSystem/Components/  AppLabel, PrimaryButton, AppTextField, ScrollStackView, GradientView,
│                         ToastPresenter, PlaceholderViewController, ComponentPreviews, <design components>
└── Resources/            Assets.xcassets, Fonts/, MockData/
```

| Arch | Shared extra | Per feature | UIKit contents |
|---|---|---|---|
| `mvvm` | `Navigation/` (Route, AppRouter) | `Features/<F>/Views` · `ViewModels` · `Models` | `Views/` = `<Screen>ViewController.swift` + any `UIView`/cell subclasses of the screen. `ViewModels/` = `@MainActor final class …: ObservableObject` with `@Published`. `AppRouter` wraps the `UINavigationController` and builds view controllers. |
| `mvvm-c` | `Coordinators/` (Coordinator protocol, AppCoordinator, Route) | `Features/<F>/Views` · `ViewModels` · `Models` · `Coordinator` | `Coordinator/<F>Coordinator.swift` builds the VC + VM and owns the moves; VMs expose closures; VCs never navigate. |
| `viper` | `Navigation/` (Route, AppNavigator) | `Modules/<M>/View` · `Interactor` · `Presenter` · `Entity` · `Router` · `Assembly` | `View/` = `<M>ViewController` + `<M>ViewInput` protocol. `Presenter/` = presenter + `<M>ViewOutput` protocol + view state. `Router/` uses `AppNavigator` and the destination's Assembly. |
| `clean-mvvm` | `Domain/…`, `Data/…`, `DI/`, `Navigation/` (Route, AppRouter) | `Presentation/<F>/Views` · `ViewModels` | `Views/` = view controllers; `DI/AppContainer` builds use cases, view models **and** view controllers. Domain/Data identical to SwiftUI. |

Tests: `<Name>Tests/<Feature>/…Tests.swift`, doubles in `<Name>Tests/Doubles/`,
`<Name>UITests/<Flow>UITests.swift` (same as SwiftUI).

## 4. Programmatic UIKit rules

- Each screen is a `final class <Screen>ViewController: UIViewController` with `init(...)` taking its
  dependencies and `required init?(coder:)` that calls `fatalError("init(coder:) is not supported")`.
- Build the hierarchy in `viewDidLoad` (or `loadView` for a custom root view). Subviews are
  `private let` properties; layout in a `private func layout()`, bindings in `private func bind()`.
- Large screens: move layout into a `<Screen>View: UIView` in the same `Views/` folder; the view
  controller keeps behaviour and bindings.
- Lists: `UICollectionView` + `UICollectionViewCompositionalLayout` (list or custom sections) +
  `UICollectionViewDiffableDataSource`. Short static content: `UIStackView` in `ScrollStackView`.
- Tab bar designs: `UITabBarController` with one `AppNavigationController` per tab; style it with
  `UITabBarAppearance` (or hide it and build the HTML tab bar as a custom view if it cannot match).
- Actions: `addAction(UIAction { [weak self] _ in … }, for: .touchUpInside)`. No `#selector` targets
  except where an API requires one (trait-change registration).
- Closures that capture `self` use `[weak self]`. Combine subscriptions are stored in
  `private var cancellables = Set<AnyCancellable>()` on the view controller.

## 5. Auto Layout conventions

- Anchors only: `translatesAutoresizingMaskIntoConstraints = false` on every view you constrain
  (`AppLabel`, `PrimaryButton`, `AppTextField`, `ScrollStackView`, `GradientView` set it themselves;
  `pin(to:)` sets it too), then one `NSLayoutConstraint.activate([...])` per block.
- Prefer `UIStackView` for CSS flex columns/rows: `gap` → `spacing`, per-item margin →
  `setCustomSpacing(_:after:)`, `align-items` → `alignment`, `justify-content: space-between` →
  `distribution = .equalSpacing` or a flexible spacer view.
- Content respects `view.safeAreaLayoutGuide`; backgrounds extend under the bars by constraining
  them to `view` (not the guide). Scroll views pinned to `view.topAnchor` get safe-area insets
  automatically (`contentInsetAdjustmentBehavior = .automatic`).
- Screens with text input put the bottom of their content on `view.keyboardLayoutGuide.topAnchor`
  (`ScrollStackView.install(in:)` does it).
- Fixed bottom bars (CSS `position: fixed; bottom: 0`): pin to `view.bottomAnchor`, inner content
  to `safeAreaLayoutGuide.bottomAnchor`, and give the scroll view a bottom content inset equal to the bar height.
- No frame arithmetic except in `layoutSubviews` for things Auto Layout cannot do (shadow paths,
  masks). Never hard-code the screen size.
- Break ties explicitly: `setContentHuggingPriority` / `setContentCompressionResistancePriority`
  on labels next to each other; watch the console for "Unable to simultaneously satisfy constraints"
  and fix every one before handing over.

## 6. CSS → UIKit mapping (px = pt when the HTML viewport width equals the device width in points)

| CSS | UIKit |
|---|---|
| `padding`, `margin` | constraint constants or `ScrollStackView(insets:)`; `directionalLayoutMargins` on containers |
| `width/height` | `widthAnchor`/`heightAnchor` constants; `min-height` → `greaterThanOrEqualToConstant` |
| `border-radius` | `layer.cornerRadius` + `layer.cornerCurve = .continuous`; `50%` → half the height in `layoutSubviews` |
| `border: 1px solid c` | `layer.borderWidth = 1`, `layer.borderColor = c.resolvedColor(with: traitCollection).cgColor`, re-applied on trait change |
| `box-shadow: x y blur rgba(…, a)` | `applyShadow(ShadowToken)`: `shadowRadius = blur / 2`, `shadowOpacity = a`, plus `shadowPath` for performance |
| `background: linear-gradient(…)` | `GradientView(gradient: GradientToken(cssAngle:…))` |
| `opacity` | `alpha` |
| `font-family/size/weight` | `TextStyle(fontName:size:weight:)` with the PostScript name |
| `line-height` | `TextStyle.lineHeight` → paragraph min/max line height (+ baseline offset) via `AppLabel` |
| `letter-spacing` | `TextStyle.letterSpacing` → `.kern` (em values × font size) |
| `text-transform: uppercase` | `TextStyle.uppercase` |
| `text-overflow: ellipsis; white-space: nowrap` | `label.numberOfLines = 1; label.truncation = .byTruncatingTail` |
| `-webkit-line-clamp: n` | `numberOfLines = n`, `truncation = .byTruncatingTail` |
| `object-fit: cover` / `contain` | `contentMode = .scaleAspectFill` + `clipsToBounds = true` / `.scaleAspectFit` |
| `display: none` in a flex column | `isHidden = true` on an arranged subview (the stack collapses it) |
| `position: sticky` header | a header view outside the scroll view, or collection view `pinToVisibleBounds` boundary supplementary item |
| horizontal carousel with snap | `UICollectionView` compositional section with `orthogonalScrollingBehavior = .groupPagingCentered` (or `.paging`) |
| `transition: … 200ms` | `UIView.animate(withDuration: 0.2)` |

## 7. Fonts

TTF/OTF only, copied by `import_assets.py` into `Resources/Fonts/`, registered at launch by
`FontRegistrar.registerAll()` in `AppDelegate` (no `UIAppFonts` key needed). Get PostScript names with
`python3 <plugin_root>/scripts/font_names.py <Name>/Resources/Fonts/*`. `UIFont(name:size:)` returns nil
for a wrong name and `TextStyle.font` falls back to the system font **silently**: verify in the
first visual-QA round. Text fields use `TextStyle.font` directly (no line height).
Dynamic Type: fonts are fixed at the CSS size for fidelity. If an approved gap decision requires
Dynamic Type, wrap fonts with `UIFontMetrics(forTextStyle:).scaledFont(for:)`, scale `lineHeight`
by the same factor, and set `adjustsFontForContentSizeCategory = true`.

## 8. Light/dark

- Every colour token is a dynamic `UIColor` (`UIColor.dynamic(light:dark:)`), so views using
  `backgroundColor`, `textColor`, `tintColor` and attributed-string colours follow the theme for free.
- `CGColor`s (`layer.borderColor`, `shadowColor`, `CAGradientLayer.colors`) do **not**: resolve
  them with `resolvedColor(with: traitCollection)` and re-apply them in a method registered with
  `registerForTraitChanges([UITraitUserInterfaceStyle.self], action: #selector(...))`.
  (`traitCollectionDidChange` is deprecated in iOS 17.)
- The in-app theme switch (if the HTML has one) sets `ThemeStore.theme`, which sets
  `window.overrideUserInterfaceStyle` (`.unspecified` = follow the system). Inject the
  `ThemeStore` into the settings screen; never set `overrideUserInterfaceStyle` on individual controllers.
- Visual QA of dark screens: add `"args": ["-theme", "dark"]` to the route in `routes.json`.
- HTML without a dark theme: `ThemeStore.supportsDarkMode = false` (the app always renders light).

## 9. Assets

`import_assets.py` is unchanged: SVGs become vector imagesets ("preserves-vector-representation"),
rasters get @2x/@3x slots. Load with `UIImage(named: "ic_eye")` or the generated symbols
(`UIImage(resource: .icEye)`, enabled by `ASSETCATALOG_COMPILER_GENERATE_SWIFT_ASSET_SYMBOL_EXTENSIONS`).
Icons tinted by CSS colour: `.withRenderingMode(.alwaysTemplate)` + `tintColor`. Size images with
constraints, never with the asset's intrinsic size (SVG viewBoxes rarely equal the CSS size).

## 10. Navigation

- One `AppNavigationController` (bar hidden, swipe-back kept) per flow/tab, owned by the navigation
  owner of the architecture (`AppRouter`, `AppCoordinator`, `AppNavigator`).
- Push: `pushViewController(_:animated:)`. Replace the stack when the user may not come back
  (after login: `setViewControllers([home], animated: true)`). Pop: `popViewController(animated:)`.
- Bottom sheets: `presentSheet(_:height:)` (`UISheetPresentationController` with a custom detent
  equal to the HTML sheet height, grabber, corner radius `AppRadius.sheet`); `.medium()/.large()`
  when the HTML sheet is resizable. Full-screen modals: `modalPresentationStyle = .fullScreen`.
- Alerts/confirmations: `UIAlertController` with the HTML copy; custom-designed dialogs are a view
  controller with `modalPresentationStyle = .overFullScreen` and a dimmed background.
- Present from the navigation controller (or the topmost presented controller), never from a view
  controller that has been popped.
- Root switches (logout): replace the navigation stack; for a full app reset set
  `window.rootViewController` inside `UIView.transition(with: window, duration: 0.3, options: .transitionCrossDissolve)`.

## 11. Accessibility identifiers

`<screen>.<element>` exactly as in SwiftUI (`login.email`, `login.password`, `login.password.reveal`,
`login.password.error`, `login.formError`, `login.submit`, `home.greeting`, `home.transfer`,
`transfer.title`, `toast.message`). Set `accessibilityIdentifier` on the leaf UIKit control:
`UITextField` → `app.textFields[...]` (a secure field → `app.secureTextFields[...]`, and after the
reveal toggle it becomes a `textFields` element), `UIButton` → `app.buttons[...]`, `UILabel` →
`app.staticTexts[...]`. A plain container `UIView` with an identifier is usually not in the
accessibility tree; give the identifier to its control or set `isAccessibilityElement = true`
plus an `accessibilityLabel` on purpose. Hidden views (`isHidden = true`) do not exist for XCUITest,
which is how "error not shown" is asserted. Buttons that swap their title for a spinner keep an
explicit `accessibilityLabel` (PrimaryButton does).

## 12. Launch arguments (same contract as SwiftUI)

| Argument | Read by | Effect |
|---|---|---|
| `-use-mock-api` | `AppEnvironment.current` | `MockAPIClient` |
| `-api-base-url <url>` | `AppEnvironment.current` | live client on that URL |
| `-mock-scenario <mockFile>=<scenario>` | `MockAPIClient` | serves `<mockFile>__<scenario>.json` |
| `-ui-testing` | `AppDependencies`/`AppContainer`, `ThemeStore` | in-memory token store, no persisted theme |
| `-start-route <route>` | `SceneDelegate` / `AppCoordinator.start()` (`#if DEBUG`) | opens that screen directly via `Route(launchValue:)` |
| `-theme light\|dark` | `ThemeStore` | forces the theme (visual QA) |

Every screen in `Navigation_Flow.md` gets a `Route` case and a `Route(launchValue:)` entry, as in SwiftUI.

## 13. Build, run, test

```bash
# build (zero errors before features start, and after every feature batch)
xcodebuild -project <p> -scheme <Name> -destination 'id=<UDID>' -derivedDataPath <out>/.build build
# run on the simulator chosen at intake
xcrun simctl boot <UDID>; xcrun simctl install <UDID> <out>/.build/Build/Products/Debug-iphonesimulator/<Name>.app
xcrun simctl launch <UDID> <bundle-id> -use-mock-api
# tests
xcodebuild -project <p> -scheme <Name> -destination 'id=<UDID>' -derivedDataPath <out>/.build \
  -parallel-testing-enabled NO -resultBundlePath <out>/.build/TestResults.xcresult test 2>&1 | tail -80
```

Use the simulator **UDID** (names sometimes fail to resolve). Keep `-parallel-testing-enabled NO`
(cloned simulators break UI-test runners). Delete an old `.xcresult` first. The unit-test target is
hosted by the app, so `SceneDelegate` runs during unit tests: keep it side-effect free (no network
at launch).

## 14. XCUITest

Same pattern as `skills/test-generation/SKILL.md` (launch with `-ui-testing -use-mock-api`,
`waitForExistence`, never `sleep`). UIKit specifics:
- `typeText` needs keyboard focus: `tap()` the field first. Return key: `app.keyboards.buttons["Return"]`
  or tap the next field.
- Secure fields: query `app.secureTextFields["login.password"]`; after tapping `login.password.reveal`
  the same field is `app.textFields["login.password"]`.
- Sheets: assert an element inside the sheet (`app.staticTexts["transfer.title"]`); dismiss with a
  swipe down on it (`swipeDown()`) or its close button.
- A screen deep in the flow: launch with `-start-route <route>` instead of clicking through.
- If animations make a test flaky, wait for the destination element; do not disable animations
  globally (it changes what visual QA captures).

## 15. Screenshots for visual QA

`scripts/capture_sim_screens.py` works unchanged: it launches the app with
`-use-mock-api -ui-testing -start-route <route> [extra args]` and screenshots the simulator. The
UIKit `SceneDelegate`/`AppCoordinator` honours `-start-route` exactly like the SwiftUI root, so
`routes.json` is the same. States not reachable by route (open sheets, validation errors, scrolled
positions, keyboard) are captured with the XCUITest screenshot tour from `visual-validation`.

## 16. Fidelity notes

- `UILabel` has no CSS half-leading: `AppLabel` with a `TextStyle.lineHeight` reproduces line boxes;
  compare first-line baselines in visual QA and tune `baselineOffset` once in `TextStyle`, not per screen.
- Text fields: the HTML placeholder colour, caret colour (`tintColor`) and padding are part of the
  component, not the screen.
- `UIButton.Configuration` adds its own insets: `PrimaryButton` sets `contentInsets` explicitly;
  do the same for every custom button.
- System navigation bar, tab bar and sheet grabber look different from HTML: draw the HTML version
  as custom views when the visual difference is High; otherwise record it as a platform difference.
- Status bar text colour follows the theme; override `preferredStatusBarStyle` only where the HTML
  header colour demands it (and set it on the navigation controller's `childForStatusBarStyle`).

## 17. Common UIKit pitfalls

- Forgetting `translatesAutoresizingMaskIntoConstraints = false` → conflicting autoresizing constraints.
- Setting `layer.borderColor`/`shadowColor` once → wrong colour after a theme switch.
- `@Published` emits **before** the property changes (willSet): use the value passed to `sink`,
  never re-read the view model inside the closure.
- Strong `self` in Combine/`UIAction`/coordinator closures → view controllers never deallocate.
- Coordinators not retained (`childCoordinators`) → closures fire into nil and navigation silently stops.
- Pushing or presenting before the view is in a window → "Attempt to present … whose view is not in
  the window hierarchy". Present from the navigation controller.
- `isNavigationBarHidden = true` without the gesture delegate → swipe-back stops working.
- `isSecureTextEntry` toggled → the next keystroke clears the field (system behaviour); re-set
  `text` after toggling (AppTextField does) and do not fight the clear-on-edit for secure fields.
- `UIButton.Configuration.filled()` greys the background when disabled → use `.plain()` and own the states.
- A wrong PostScript font name never crashes: it falls back to the system font.
- Two `@main` types (a leftover `<Name>App.swift`) → "multiple main" build error; UIKit projects
  have only `AppDelegate` with `@main`.
- Synchronized folders copy resources flat: mock JSON and asset names must be unique bundle-wide.
- Storyboard or XIB files dropped into the folder are compiled too; do not add any.
