# Platform: Android KMP (Compose Multiplatform)

> Status: **Templates written without a build; verified on first project build (v2.0.0).**
> Every file here was reviewed by reading only. The first real project build is the verification
> step. Record any fix it needs in this file and in the generator.

One Kotlin codebase builds one Android app and one iOS app. Compose UI, view models, networking,
validation, navigation and design tokens live in `commonMain`. Only a few platform pieces (secure
token storage, launch options, HTTP engine, image picker) have `actual` implementations in
`androidMain` and `iosMain`. The iOS app is a thin Xcode project that embeds the shared
`ComposeApp` framework and shows `MainViewController()`.

Read in order: this file, `shared-foundation.md`, then the file for the selected architecture:

| `state.inputs.architecture` | Reference | Feature root (package) | Navigation owner |
|---|---|---|---|
| `mvvm` | `mvvm.md` | `features/<f>/{ui,viewmodel,model}` | `AppNavHost` (navigation-compose); screens expose callbacks |
| `mvi` | `mvi.md` | `features/<f>/{ui,contract,viewmodel}` + `core/mvi` | `AppNavHost`; screens react to one-shot `Effect`s |
| `clean-mvvm` | `clean-mvvm.md` | `presentation/<f>/{ui,viewmodel}` + `domain/` + `data/` + `di/` | `AppNavHost` |

Generator: `python3 <plugin_root>/scripts/platforms/android-kmp/create_project.py --name ShopApp
--package com.example.shop --dir <out>/Application [--arch mvvm|mvi|clean-mvvm] [--features "Login,Home"]`.
It writes every file shown in these references. The code blocks are its templates, so docs and
generated code always match. In the samples, `DemoApp` is the app name and `com.example.demo` is
the package. The generator replaces both.

## `// File:` header grammar (used in all android-kmp references)

| Header | Written to |
|---|---|
| `// File: core/network/Endpoint.kt` | `composeApp/src/commonMain/kotlin/<package path>/core/network/Endpoint.kt` |
| `// File: androidMain:MainActivity.kt` | `composeApp/src/androidMain/kotlin/<package path>/MainActivity.kt` (same for `iosMain:`, `commonTest:`, `iosTest:`, `androidInstrumentedTest:`) |
| `// File: /settings.gradle.kts` | project-root-relative path (Gradle files, manifest, composeResources, `iosApp/`) |
| `// Also: androidInstrumentedTest:…` | (second line) the same content is also written there |

The header line is not copied into the file. Write new files with the same convention.

## What gets built

```
<Name>/                                  (Gradle root = the Android Studio / IntelliJ project)
├── settings.gradle.kts  build.gradle.kts  gradle.properties
├── gradle/libs.versions.toml            version catalog (pins below)
├── gradle/wrapper/gradle-wrapper.properties   (+ gradle-wrapper.jar, gradlew, gradlew.bat: see "Gradle wrapper")
├── composeApp/
│   ├── build.gradle.kts                 KMP + Android application + Compose + serialization
│   └── src/
│       ├── commonMain/kotlin/<pkg>/      App(), features, core, design system (≈95% of the code)
│       ├── commonMain/composeResources/  drawable/ font/ files/mockdata/ values/strings.xml
│       ├── androidMain/kotlin/<pkg>/     MainActivity, actuals (EncryptedSharedPreferences, OkHttp, intent extras)
│       ├── androidMain/AndroidManifest.xml  androidMain/res/values/strings.xml
│       ├── iosMain/kotlin/<pkg>/         MainViewController(), actuals (Keychain, Darwin, NSProcessInfo)
│       ├── commonTest/kotlin/<pkg>/      kotlin.test unit tests (run on JVM and iOS simulator)
│       ├── iosTest/kotlin/<pkg>/         Compose UI tests (runComposeUiTest, headless on the simulator)
│       └── androidInstrumentedTest/kotlin/<pkg>/   same Compose UI tests on a device/emulator
└── iosApp/
    ├── iosApp.xcodeproj                 target "iosApp", PRODUCT_NAME = <Name>, synchronized folders
    ├── Info.plist                       (outside the synchronized folder on purpose)
    ├── iosApp/                          iOSApp.swift, ContentView.swift, Assets.xcassets
    └── iosAppUITests/                   XCUITest smoke test
```

`iosApp.xcodeproj` has a **"Compile Kotlin Framework"** Run Script phase that runs before
Sources: `./gradlew :composeApp:embedAndSignAppleFrameworkForXcode`. It also sets
`FRAMEWORK_SEARCH_PATHS = $(SRCROOT)/../composeApp/build/xcode-frameworks/$(CONFIGURATION)/$(SDK_NAME)`,
`OTHER_LDFLAGS = -framework ComposeApp` and `ENABLE_USER_SCRIPT_SANDBOXING = NO` (Gradle has to write
outside the sandbox). The framework is static (`isStatic = true`), so nothing has to be embedded.

## Version pins

Chosen as one set that is known to exist and to work together (Compose Multiplatform 1.8.2 line).
Upgrade them together, never one at a time. The CMP release notes list the matching
`org.jetbrains.androidx.*` versions.

| Item | Pin | Notes |
|---|---|---|
| Kotlin (+ `plugin.compose`, `plugin.serialization`) | 2.2.21 | Compose compiler plugin version = Kotlin version |
| Compose Multiplatform (`org.jetbrains.compose`) | 1.8.2 | `compose.material3` etc. resolve to 1.8.2 |
| Android Gradle Plugin | 8.11.1 | needs Gradle ≥ 8.13, JDK 17 |
| Gradle | 8.14.3 (`-bin`) | already in `~/.gradle/wrapper/dists` on this Mac |
| compileSdk / targetSdk / minSdk | 36 / 36 / 24 | platform 36 is installed |
| Ktor client (core, okhttp, darwin) | 3.2.3 | no ContentNegotiation needed (JSON is handled by `ApiJson`) |
| kotlinx-serialization-json | 1.9.0 | |
| kotlinx-coroutines (core, android, test) | 1.10.2 | |
| `org.jetbrains.androidx.lifecycle` viewmodel-compose / runtime-compose | 2.9.1 | multiplatform `ViewModel`, `viewModel {}`, `collectAsStateWithLifecycle` |
| `org.jetbrains.androidx.navigation:navigation-compose` | 2.9.0-beta03 | type-safe `@Serializable` routes on both platforms |
| `com.russhwolf:multiplatform-settings(-no-arg)` | 1.3.0 | theme override + `KeychainSettings` on iOS |
| `androidx.security:security-crypto` | 1.0.0 | EncryptedSharedPreferences (deprecated upstream in 1.1.x, still works; swap for a Keystore-backed store later if required) |
| `androidx.activity:activity-compose` | 1.10.1 | `enableEdgeToEdge()`, `setContent`, photo picker |
| `androidx.compose.ui:ui-test-junit4` / `ui-test-manifest` | 1.8.2 | Android instrumented Compose UI tests |
| `androidx.test:runner` | 1.6.2 | |
| DI | manual | `AppDependencies` / `AppContainer` (no Koin; add it only if the existing project uses it) |

If dependency resolution fails for one pin (most likely `navigation-compose 2.9.0-beta03`), use the
version that the Compose Multiplatform 1.8.2 release notes list. Do not mix lines.

### Build files

```toml
# File: /gradle/libs.versions.toml
[versions]
agp = "8.11.1"
android-compileSdk = "36"
android-minSdk = "24"
android-targetSdk = "36"
androidx-activity = "1.10.1"
androidx-compose-test = "1.8.2"
androidx-lifecycle = "2.9.1"
androidx-navigation = "2.9.0-beta03"
androidx-security-crypto = "1.0.0"
androidx-test-runner = "1.6.2"
composeMultiplatform = "1.8.2"
kotlin = "2.2.21"
kotlinx-coroutines = "1.10.2"
kotlinx-serialization = "1.9.0"
ktor = "3.2.3"
multiplatform-settings = "1.3.0"

[libraries]
kotlin-test = { module = "org.jetbrains.kotlin:kotlin-test", version.ref = "kotlin" }
kotlin-test-junit = { module = "org.jetbrains.kotlin:kotlin-test-junit", version.ref = "kotlin" }
kotlinx-coroutines-core = { module = "org.jetbrains.kotlinx:kotlinx-coroutines-core", version.ref = "kotlinx-coroutines" }
kotlinx-coroutines-android = { module = "org.jetbrains.kotlinx:kotlinx-coroutines-android", version.ref = "kotlinx-coroutines" }
kotlinx-coroutines-test = { module = "org.jetbrains.kotlinx:kotlinx-coroutines-test", version.ref = "kotlinx-coroutines" }
kotlinx-serialization-json = { module = "org.jetbrains.kotlinx:kotlinx-serialization-json", version.ref = "kotlinx-serialization" }
ktor-client-core = { module = "io.ktor:ktor-client-core", version.ref = "ktor" }
ktor-client-okhttp = { module = "io.ktor:ktor-client-okhttp", version.ref = "ktor" }
ktor-client-darwin = { module = "io.ktor:ktor-client-darwin", version.ref = "ktor" }
androidx-activity-compose = { module = "androidx.activity:activity-compose", version.ref = "androidx-activity" }
androidx-lifecycle-viewmodel-compose = { module = "org.jetbrains.androidx.lifecycle:lifecycle-viewmodel-compose", version.ref = "androidx-lifecycle" }
androidx-lifecycle-runtime-compose = { module = "org.jetbrains.androidx.lifecycle:lifecycle-runtime-compose", version.ref = "androidx-lifecycle" }
androidx-navigation-compose = { module = "org.jetbrains.androidx.navigation:navigation-compose", version.ref = "androidx-navigation" }
androidx-security-crypto = { module = "androidx.security:security-crypto", version.ref = "androidx-security-crypto" }
androidx-compose-ui-test-junit4 = { module = "androidx.compose.ui:ui-test-junit4", version.ref = "androidx-compose-test" }
androidx-compose-ui-test-manifest = { module = "androidx.compose.ui:ui-test-manifest", version.ref = "androidx-compose-test" }
androidx-test-runner = { module = "androidx.test:runner", version.ref = "androidx-test-runner" }
multiplatform-settings = { module = "com.russhwolf:multiplatform-settings", version.ref = "multiplatform-settings" }
multiplatform-settings-noarg = { module = "com.russhwolf:multiplatform-settings-no-arg", version.ref = "multiplatform-settings" }

[plugins]
androidApplication = { id = "com.android.application", version.ref = "agp" }
composeMultiplatform = { id = "org.jetbrains.compose", version.ref = "composeMultiplatform" }
composeCompiler = { id = "org.jetbrains.kotlin.plugin.compose", version.ref = "kotlin" }
kotlinMultiplatform = { id = "org.jetbrains.kotlin.multiplatform", version.ref = "kotlin" }
kotlinSerialization = { id = "org.jetbrains.kotlin.plugin.serialization", version.ref = "kotlin" }
```

```kotlin
// File: /settings.gradle.kts
rootProject.name = "DemoApp"

pluginManagement {
    repositories {
        google {
            mavenContent {
                includeGroupAndSubgroups("androidx")
                includeGroupAndSubgroups("com.android")
                includeGroupAndSubgroups("com.google")
            }
        }
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositories {
        google {
            mavenContent {
                includeGroupAndSubgroups("androidx")
                includeGroupAndSubgroups("com.android")
                includeGroupAndSubgroups("com.google")
            }
        }
        mavenCentral()
    }
}

include(":composeApp")
```

```kotlin
// File: /build.gradle.kts
plugins {
    alias(libs.plugins.androidApplication) apply false
    alias(libs.plugins.composeMultiplatform) apply false
    alias(libs.plugins.composeCompiler) apply false
    alias(libs.plugins.kotlinMultiplatform) apply false
    alias(libs.plugins.kotlinSerialization) apply false
}
```

```kotlin
// File: /composeApp/build.gradle.kts
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlinMultiplatform)
    alias(libs.plugins.androidApplication)
    alias(libs.plugins.composeMultiplatform)
    alias(libs.plugins.composeCompiler)
    alias(libs.plugins.kotlinSerialization)
}

kotlin {
    androidTarget {
        compilerOptions {
            jvmTarget.set(JvmTarget.JVM_17)
        }
    }

    listOf(iosArm64(), iosSimulatorArm64()).forEach { iosTarget ->
        iosTarget.binaries.framework {
            baseName = "ComposeApp"
            isStatic = true
        }
    }

    compilerOptions {
        // expect/actual classes (PlatformContext) are Beta; this only silences the warning.
        freeCompilerArgs.add("-Xexpect-actual-classes")
    }

    sourceSets {
        commonMain.dependencies {
            implementation(compose.runtime)
            implementation(compose.foundation)
            implementation(compose.material3)
            implementation(compose.ui)
            implementation(compose.components.resources)
            implementation(compose.components.uiToolingPreview)
            implementation(libs.androidx.lifecycle.viewmodel.compose)
            implementation(libs.androidx.lifecycle.runtime.compose)
            implementation(libs.androidx.navigation.compose)
            implementation(libs.kotlinx.coroutines.core)
            implementation(libs.kotlinx.serialization.json)
            implementation(libs.ktor.client.core)
            implementation(libs.multiplatform.settings)
            implementation(libs.multiplatform.settings.noarg)
        }
        androidMain.dependencies {
            implementation(compose.preview)
            implementation(libs.androidx.activity.compose)
            implementation(libs.kotlinx.coroutines.android)
            implementation(libs.ktor.client.okhttp)
            implementation(libs.androidx.security.crypto)
        }
        iosMain.dependencies {
            implementation(libs.ktor.client.darwin)
        }
        commonTest.dependencies {
            implementation(libs.kotlin.test)
            implementation(libs.kotlinx.coroutines.test)
        }
        iosTest.dependencies {
            @OptIn(org.jetbrains.compose.ExperimentalComposeLibrary::class)
            implementation(compose.uiTest)
        }
    }
}

android {
    namespace = "com.example.demo"
    compileSdk = libs.versions.android.compileSdk.get().toInt()

    defaultConfig {
        applicationId = "com.example.demo"
        minSdk = libs.versions.android.minSdk.get().toInt()
        targetSdk = libs.versions.android.targetSdk.get().toInt()
        versionCode = 1
        versionName = "1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
    buildTypes {
        getByName("release") {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    // Compose UI tests in androidInstrumentedTest (connectedAndroidTest).
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.kotlin.test.junit) // kotlin.test API in androidInstrumentedTest
    androidTestImplementation(libs.androidx.test.runner)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
}

compose.resources {
    publicResClass = false
    packageOfResClass = "com.example.demo.generated.resources"
}
```

```properties
# File: /gradle.properties
kotlin.code.style=official
kotlin.daemon.jvmargs=-Xmx2048M
org.gradle.jvmargs=-Xmx4096M -Dfile.encoding=UTF-8
org.gradle.configuration-cache=true
org.gradle.caching=true
android.useAndroidX=true
android.nonTransitiveRClass=true
# Kotlin/Native prints a warning when Xcode is newer than the versions it was tested with.
kotlin.apple.xcodeCompatibility.nowarn=true
```

```properties
# File: /gradle/wrapper/gradle-wrapper.properties
distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\://services.gradle.org/distributions/gradle-8.14.3-bin.zip
networkTimeout=10000
validateDistributionUrl=true
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
```

```xml
<!-- File: /composeApp/src/androidMain/AndroidManifest.xml -->
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.INTERNET" />

    <application
        android:allowBackup="false"
        android:label="@string/app_name"
        android:supportsRtl="true"
        android:theme="@android:style/Theme.Material.Light.NoActionBar">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
```

```xml
<!-- File: /composeApp/src/androidMain/res/values/strings.xml -->
<resources>
    <string name="app_name">DemoApp</string>
</resources>
```

## Gradle wrapper (consent required in Phase 3)

The generator writes `gradle-wrapper.properties` pinned to 8.14.3 and a minimal `gradlew` launcher.
It does **not** download anything. Before the first build, ask the user (Phase 3 gate) and say what
will be downloaded and roughly how big it is:

1. **`gradle/wrapper/gradle-wrapper.jar` (≈45 KB)**. Pick one, in this order:
   - copy it from an existing Gradle project with `create_project.py … --wrapper-from <project>`
     (copies `gradlew`, `gradlew.bat` and the jar, but never the properties);
   - or generate it offline from the cached distribution: in an empty folder, run
     `~/.gradle/wrapper/dists/gradle-8.14.3-bin/<hash>/gradle-8.14.3/bin/gradle wrapper --gradle-version 8.14.3`
     and copy `gradlew`, `gradlew.bat` and `gradle/wrapper/gradle-wrapper.jar` (the generator prints the exact path);
   - or download it (needs consent).
2. **Gradle 8.14.3 distribution (≈130 MB)**: already cached on this Mac, so no download.
3. **Dependencies (≈1–1.5 GB into `~/.gradle/caches`)** and the **Kotlin/Native toolchain
   (≈0.6–1 GB into `~/.konan`, first iOS build only)**. Check free disk space first (`df -h ~`).
   Below ~5 GB free, tell the user that the build will probably fail.

JDK: AGP 8.11 needs JDK 17. On this Mac it is Homebrew's keg-only `openjdk@17`, which
`/usr/libexec/java_home` does not list. Export
`JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home` (or set `org.gradle.java.home`
in `~/.gradle/gradle.properties`). The Xcode Run Script phase looks in the same places.
`local.properties` must contain `sdk.dir=/Users/<user>/Library/Android/sdk`. The generator writes it
when `~/Library/Android/sdk` exists, or you can set `ANDROID_HOME`.

## Folder layout per architecture (package-relative, `commonMain/kotlin/<pkg>/`)

```
App.kt                         App() composable (entry for both platforms)
app/                           PlatformContext, LaunchOptions, AppDependencies (mvvm, mvi)
navigation/                    Routes.kt (@Serializable routes + launch values), AppNavHost.kt
core/network/                  Endpoint, ApiClient, ApiException, ApiJson, KtorApiClient, MockApiClient,
                               AppEnvironment, HttpClientFactory (expect)
core/storage/                  TokenStore (+ expect factory), ThemePreferences
core/util/                     Validators
designsystem/theme/            AppColors (light/dark), AppTypography, AppDimens, AppTheme
designsystem/components/       PrimaryButton, AppTextField, ToastHost

mvvm:        core/network/services/<Area>Service.kt   features/<f>/{ui,viewmodel,model}/
mvi:         core/mvi/MviViewModel.kt   core/network/services/   features/<f>/{ui,contract,viewmodel}/
clean-mvvm:  di/AppContainer.kt   domain/{model,repository,usecase}/   data/{remote,dto,mapper,repository}/
             presentation/<f>/{ui,viewmodel}/
```

Kotlin rules: packages are lowercase (`features.login.viewmodel`), one public top-level type per
file, file name = type name. Composables are `PascalCase` functions in `ui/` (`LoginScreen.kt`).

## Theming (light/dark + persisted override)

`AppColors` is an `@Immutable data class` with `LightAppColors` and `DarkAppColors` instances,
provided through `LocalAppColors`. `AppTheme(themeMode)` picks a palette from `ThemeMode.SYSTEM |
LIGHT | DARK` and `isSystemInDarkTheme()`, and also maps it into a Material 3 `ColorScheme` so
stock components (sheets, snackbars, progress) match. `ThemePreferences` keeps the user's choice in
`multiplatform-settings` (`SharedPreferences` on Android, `NSUserDefaults` on iOS) and exposes it as
`StateFlow<ThemeMode>`. When the HTML has no dark mode, set `DarkAppColors = LightAppColors` and
write that in `Design_System.md`. Never invent a dark palette.

## Typography with Compose resources fonts

Put TTF/OTF files in `composeResources/font/` with lowercase snake_case names (`inter_regular.ttf`,
`inter_semibold.ttf`). They become `Res.font.inter_regular`. `Font(Res.font.x, FontWeight.X)` is a
`@Composable` function, so the `FontFamily` is built inside composition (`rememberAppFontFamily()`
in `AppTypography.kt`). CSS values map 1:1: `font-size: 16px` → `16.sp`, `line-height: 24px` →
`lineHeight = 24.sp` with `LineHeightStyle(Center, Trim.None)` (this is CSS half-leading),
`letter-spacing: -0.2px` → `(-0.2).sp`, `text-transform: uppercase` → `uppercase = true` in the token.
`includeFontPadding` is already `false` by default in Compose 1.5+, so text boxes match CSS.
WOFF/WOFF2 files don't work. Ask the user before downloading TTF/OTF files.

## Assets

- **SVG → XML vector drawables** in `composeResources/drawable/`:
  `python3 <plugin_root>/scripts/platforms/android-compose/svg_to_vector.py <in.svg> <out.xml>`
  (see its `--help`; it is shared with the native Android platform). Name files `ic_<name>.xml`
  (lowercase, digits, `_` only: hyphens or capitals break the generated `Res.drawable.*` accessor).
  Use them with `painterResource(Res.drawable.ic_eye)` or `vectorResource(...)`. Check every
  converted icon visually: gradients, masks, `<use>` and CSS-styled SVGs need manual fixes.
- **Bitmaps**: `composeResources/drawable/` (PNG/WebP/JPEG). For density variants use
  `drawable-xxhdpi/` etc. Same file name in each.
- **Mock data**: `composeResources/files/mockdata/<mockFile>.json` (read with `Res.readBytes`).
- **Strings** (optional): `composeResources/values/strings.xml` → `stringResource(Res.string.x)`.
  HTML copy can stay inline in the screen when it isn't reused. Keep it verbatim.
- App icons are platform-specific: Android `androidMain/res/mipmap-*`, iOS `iosApp/iosApp/Assets.xcassets/AppIcon.appiconset`.

## expect/actual (platform pieces)

| Piece | common | androidMain | iosMain |
|---|---|---|---|
| `PlatformContext` | `expect abstract class` | `actual typealias = android.content.Context` (pass the Activity) | `actual abstract class` with `INSTANCE` |
| Secure token store | `expect fun createSecureTokenStore(context)` | EncryptedSharedPreferences → `SharedPreferencesSettings` | Keychain → `KeychainSettings(service)` |
| Launch options | `expect fun readLaunchOptions(context)` | intent extras (debuggable builds only) | `NSProcessInfo.processInfo.arguments` (debug binaries only) |
| HTTP engine | `expect fun createHttpClient(config)` | `HttpClient(OkHttp)` | `HttpClient(Darwin)` |
| Image picker (only if the design needs it) | `rememberImagePicker` | `PickVisualMedia` | `PHPickerViewController` |

Use `expect fun` over `expect class` wherever you can. Keep platform files small and behind a
common interface, so view models stay testable in `commonTest`.

Image picker (add only when a screen picks a photo; the camera works the same way with
`TakePicture` on Android and `UIImagePickerController` on iOS, plus `NSCameraUsageDescription` in
`iosApp/Info.plist` and the `CAMERA` permission in the manifest):

```kotlin
// commonMain: core/platform/ImagePicker.kt
class ImagePickerLauncher(private val onLaunch: () -> Unit) { fun launch() = onLaunch() }

@Composable
expect fun rememberImagePicker(onResult: (ByteArray?) -> Unit): ImagePickerLauncher
```

```kotlin
// androidMain: core/platform/ImagePicker.android.kt
@Composable
actual fun rememberImagePicker(onResult: (ByteArray?) -> Unit): ImagePickerLauncher {
    val context = LocalContext.current
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        onResult(uri?.let { context.contentResolver.openInputStream(it)?.use { s -> s.readBytes() } })
    }
    return remember {
        ImagePickerLauncher { launcher.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
    }
}
```

```kotlin
// iosMain: core/platform/ImagePicker.ios.kt  (needs @OptIn(ExperimentalForeignApi::class))
@Composable
actual fun rememberImagePicker(onResult: (ByteArray?) -> Unit): ImagePickerLauncher {
    val delegate = remember {
        object : NSObject(), PHPickerViewControllerDelegateProtocol {
            override fun picker(picker: PHPickerViewController, didFinishPicking: List<*>) {
                picker.dismissViewControllerAnimated(true, null)
                val provider = (didFinishPicking.firstOrNull() as? PHPickerResult)?.itemProvider
                    ?: return onResult(null)
                provider.loadDataRepresentationForTypeIdentifier("public.image") { data, _ ->
                    val bytes = data?.let { d ->
                        ByteArray(d.length.toInt()).apply { usePinned { memcpy(it.addressOf(0), d.bytes, d.length) } }
                    }
                    dispatch_async(dispatch_get_main_queue()) { onResult(bytes) }
                }
            }
        }
    }
    return remember {
        ImagePickerLauncher {
            val config = PHPickerConfiguration().apply { filter = PHPickerFilter.imagesFilter; selectionLimit = 1 }
            val picker = PHPickerViewController(configuration = config).apply { this.delegate = delegate }
            UIApplication.sharedApplication.keyWindow?.rootViewController
                ?.presentViewController(picker, animated = true, completion = null)
        }
    }
}
```

## Navigation and bottom sheets

- `navigation-compose` (multiplatform) with type-safe routes: `@Serializable data object LoginRoute`,
  `@Serializable data class HomeRoute(val userId: String, val firstName: String)`. Pass IDs and small
  values only. Load anything bigger from a repository on the destination.
- `AppNavHost` is the only place that calls `navController.navigate`. Screens get callbacks
  (`onLoggedIn: (User) -> Unit`). In MVI, screens turn `Effect`s into those callbacks.
- Replacing a screen (login → home): `navigate(HomeRoute(...)) { popUpTo<LoginRoute> { inclusive = true } }`.
- Debug start route: `routeForLaunchValue(launchOptions.startRoute)` becomes the `startDestination`
  (one `when` branch per screen in `Navigation_Flow.md`, using the mock sample data).
- Bottom sheets: Material 3 `ModalBottomSheet` (`@OptIn(ExperimentalMaterial3Api::class)`), owned by
  the screen. Its visibility is state (view-model state or `rememberSaveable`), never a route. Match
  the HTML sheet's corner radius (`shape`), scrim colour (`scrimColor`) and drag handle (`dragHandle`).
  Height comes from the content. Use `Modifier.fillMaxHeight(fraction)` for fixed-height sheets.
- Back: Android system back works through `NavHost`. On iOS there is no back gesture by default
  in CMP 1.8. Draw the design's back button and call `navController.popBackStack()`.

## Test tags

- Every interactive element and every asserted text: `Modifier.testTag("<screen>.<element>")`
  (`login.email`, `login.submit`, `login.formError`, `home.greeting`). Derived tags:
  `<field>.error`, `<field>.reveal`.
- **Android**: `MainActivity` wraps `App()` in `Modifier.semantics { testTagsAsResourceId = true }`,
  so UI Automator, `adb shell uiautomator dump` and Appium see the tags as `resource-id`.
- **Compose UI tests** (`runComposeUiTest`, `onNodeWithTag`) are the main UI-test layer. They run
  on iOS (`iosSimulatorArm64Test`, headless) and Android (`connectedAndroidTest`) from the same file.
- **iOS XCUITest** (smoke tests only): CMP maps `testTag` to the UIKit `accessibilityIdentifier`
  and builds the accessibility tree when XCTest asks for it. Limits, to check on the first build:
  element types are not always UIKit's (a Compose text field may not be `app.textFields[...]`), so
  query `app.descendants(matching: .any)["login.email"]`. A `Text` exposes its text as `label`.
  Secure fields don't expose their value. Merged semantics (`Button { Text() }`) expose only the
  outer node, so put the tag on the outer node. The first query after launch can be slow, so use
  `waitForExistence(timeout: 15)`. Typing works after `tap()` (`typeText`) once the CMP text field
  has focus.

## Debug options (debug builds only)

| Option | Android (intent extra) | iOS (launch argument) | Effect |
|---|---|---|---|
| mock API | `--ez use_mock_api true` | `-use-mock-api` | `AppEnvironment.Mock` |
| base URL | `--es api_base_url https://…` | `-api-base-url https://…` | `AppEnvironment.Live(url)` |
| mock scenario | `--es mock_scenario auth_login=invalid_credentials` (comma-separated for several) | `-mock-scenario auth_login=invalid_credentials` (repeatable) | loads `<mockFile>__<scenario>.json` |
| UI testing | `--ez ui_testing true` | `-ui-testing` | in-memory token store |
| start route | `--es start_route home` | `-start-route home` | opens that screen directly |

Android: `adb shell am start -n <appId>/<namespace>.MainActivity --ez use_mock_api true --es start_route home`.
Boolean extras can also be passed as strings (`--es use_mock_api true`). Both are accepted.
Android ignores these extras in non-debuggable builds, because the launcher activity is exported
and any app could send them otherwise. iOS ignores them unless `Platform.isDebugBinary`.

## Build, run, test

```bash
cd <out>/Application/<Name>
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home

# Android
./gradlew :composeApp:assembleDebug                      # → composeApp/build/outputs/apk/debug/composeApp-debug.apk
~/Library/Android/sdk/emulator/emulator -avd Pixel_7 &    # or a device
./gradlew :composeApp:installDebug
adb shell am start -n com.example.demo/com.example.demo.MainActivity --ez use_mock_api true
./gradlew :composeApp:testDebugUnitTest                  # commonTest on the JVM
./gradlew :composeApp:connectedAndroidTest               # Compose UI tests on the emulator

# Shared tests
./gradlew :composeApp:iosSimulatorArm64Test               # commonTest + iosTest (Compose UI) on a simulator
./gradlew :composeApp:allTests                            # all host-runnable test tasks + aggregated report

# iOS app (the Run Script phase builds the Kotlin framework)
xcodebuild -project iosApp/iosApp.xcodeproj -scheme iosApp -configuration Debug \
  -destination 'id=<UDID>' -derivedDataPath <out>/.build build
#   → <out>/.build/Build/Products/Debug-iphonesimulator/<Name>.app
xcodebuild -project iosApp/iosApp.xcodeproj -scheme iosApp -destination 'id=<UDID>' \
  -derivedDataPath <out>/.build -parallel-testing-enabled NO \
  -resultBundlePath <out>/.build/TestResults.xcresult test       # XCUITest smoke tests
```

Test reports: `composeApp/build/reports/tests/<task>/index.html`, JUnit XML in
`composeApp/build/test-results/<task>/`. Read the numbers for `Test_Report.md` from those files.
The first iOS build compiles the Kotlin framework for 3–8 minutes. Later builds are incremental.

## Screenshot capture (visual QA on both targets)

- **iOS**: reuse `python3 <plugin_root>/scripts/capture_sim_screens.py --udid <UDID> --bundle-id
  <bundle id> --app <out>/.build/Build/Products/Debug-iphonesimulator/<Name>.app --routes routes.json
  --out <out>/Visual_QA/ios/round_<n> --root <out>`. It passes `-use-mock-api -ui-testing
  -start-route <route>` and `iosMain` reads those flags, so `routes.json` is the same format as for SwiftUI.
- **Android**: `python3 <plugin_root>/scripts/platforms/android-compose/capture_screens.py` (see
  its `--help`; same `routes.json` idea, launched via `adb` with the `use_mock_api`, `ui_testing`,
  `start_route`, `mock_scenario` extras listed above). Install the APK first (`installDebug`).
- Compare both against the HTML. iOS and Android captures of a shared Compose screen should be
  almost identical except for system bars. A difference between them points at a platform
  inset or font issue, not at the screen code.

## Fidelity notes

- 1 CSS px = 1 dp = 1 iOS pt when the HTML viewport width equals the device width. Use `.dp`/`.sp` with measured values.
- Edge to edge on both platforms: `enableEdgeToEdge()` on Android and `.ignoresSafeArea()` in
  `ContentView.swift`. Compose then handles insets: `Scaffold` padding or `Modifier.safeDrawingPadding()`
  / `windowInsetsPadding(WindowInsets.safeDrawing)`. Backgrounds go edge to edge, content goes inside.
- Font scale: `sp` follows the user's text size. At 100% it equals the CSS. Visual QA runs at 100%.
- CSS `linear-gradient(<angle>)` → `Brush.linearGradient` with start/end offsets computed from the
  angle (helper `cssLinearGradient` in `AppColors.kt`). `box-shadow` → `Modifier.shadow(elevation,
  shape, ambientColor, spotColor)`. This is approximate, so compare visually.
- `object-fit: cover` → `ContentScale.Crop` + `Modifier.clipToBounds()`.
- Ripple: the HTML has none, so Material ripples on custom components are visual noise. Use
  `indication = null` only where the HTML has no pressed state, and keep a pressed state where it has one.
- Text field cursor/selection colours and keyboard appearance are platform-drawn. Document them, don't chase them.

## KMP pitfalls

- **Dispatchers.Main**: `viewModelScope` uses `Dispatchers.Main.immediate` (main queue on iOS).
  Tests must call `Dispatchers.setMain(StandardTestDispatcher())` in `@BeforeTest` and `resetMain()`
  in `@AfterTest`, or `testDebugUnitTest` fails with "Module with the Main dispatcher is missing".
- **Kotlin/Native threads/memory**: the new memory model allows sharing objects across threads,
  but UIKit calls (presenting controllers, Keychain prompts) must happen on the main thread. Use
  `dispatch_async(dispatch_get_main_queue())` from callbacks that come in on background queues.
  Do blocking work (`readBytes`, JSON parsing of big files) on `Dispatchers.Default`.
  `Dispatchers.IO` exists on native too (kotlinx-coroutines ≥ 1.7).
- **Exceptions across the Swift boundary**: Kotlin exceptions that escape into Swift crash the app.
  The Swift side only calls `MainViewController()`, so keep it that way and handle errors in Kotlin.
- **`CancellationException`**: never swallow it in `catch (e: Exception)`. Rethrow it first
  (see `KtorApiClient`).
- **Resource naming**: `composeResources` file names must be valid Kotlin identifiers after the
  extension is removed (lowercase, digits, `_`). The same name in `drawable/` and `font/` is fine,
  but keep names unique within a folder type. Changing resources needs a Gradle sync/build before the IDE
  sees new `Res.*` accessors. Don't put hidden or placeholder files (`.gitkeep`) inside `composeResources/*`.
- **`Res` package**: fixed to `<package>.generated.resources` (`compose.resources { packageOfResClass }`).
  Import `<package>.generated.resources.Res` and `<package>.generated.resources.<name>`.
- **iOS build from Xcode**: the Run Script phase needs `JAVA_HOME`, and the script exports it.
  `ENABLE_USER_SCRIPT_SANDBOXING` must stay `NO`. The `Compile Kotlin Framework` phase must stay
  before `Sources`. Custom build configurations need `KOTLIN_FRAMEWORK_BUILD_TYPE=debug|release`.
- **Config changes on Android**: `App()` remembers `AppDependencies` per Activity instance, so
  rotation rebuilds it (view models survive in their ViewModelStore). The app is portrait-only.
  If that changes, move dependency creation into an `Application` subclass.
- **Previews**: `@Preview` from `org.jetbrains.compose.ui.tooling.preview` works in Android Studio
  for `commonMain` composables. Give each screen a preview with fake services.
- **Material 3 experimental APIs** (`ModalBottomSheet`, `rememberModalBottomSheetState`) need
  `@OptIn(ExperimentalMaterial3Api::class)`.
