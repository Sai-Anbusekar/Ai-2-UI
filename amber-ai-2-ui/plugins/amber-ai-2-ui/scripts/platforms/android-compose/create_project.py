#!/usr/bin/env python3
"""Create a new Android (Kotlin + Jetpack Compose) Gradle project for amber-ai-2-ui.

Writes a complete single-module project that follows
skills/architecture-patterns/references/android-compose/PLATFORM.md:

  <dir>/settings.gradle.kts, build.gradle.kts, gradle.properties, .gitignore,
  <dir>/gradle/libs.versions.toml               (pinned versions, see PLATFORM.md)
  <dir>/gradle/wrapper/gradle-wrapper.properties (Gradle 8.13, bin)
  <dir>/local.properties                         (sdk.dir, only if an SDK is found)
  <dir>/app/build.gradle.kts, app/proguard-rules.pro
  <dir>/app/src/main/AndroidManifest.xml, app/src/debug/AndroidManifest.xml
  <dir>/app/src/main/java/<pkg>/MainActivity.kt, MainApplication.kt
  <dir>/app/src/main/java/<pkg>/app/AppRoot.kt (placeholder root, replace it), app/LaunchOptions.kt
  <dir>/app/src/main/java/<pkg>/<architecture folders>/ (one package per feature)
  <dir>/app/src/main/res/values/{strings,themes}.xml, values-night/themes.xml, res/font/, res/drawable/
  <dir>/app/src/main/assets/mockdata/
  <dir>/app/src/test/...      LaunchOptionsTest.kt, testutil/MainDispatcherRule.kt
  <dir>/app/src/androidTest/... AppLaunchTest.kt

NOT written: gradlew, gradlew.bat, gradle/wrapper/gradle-wrapper.jar (not shipped with the
plugin). Phase 3 must ask the user before obtaining them; see the printed next steps.

Existing files are never overwritten. --force-gradle rewrites only the Gradle build files
(settings/build scripts, version catalog, wrapper properties, gradle.properties), never sources.

Usage:
  python3 create_project.py --name ShopApp --package com.example.shop --dir <path> \
      [--arch mvvm|mvi|clean-mvvm] [--features "Login,Home"] [--min-sdk 26] [--force-gradle]

Stdlib only; Python 3.9+. Templates written without a build; verified on first project build (v2.0.0).
"""
import argparse
import os
import re
import sys

VERSIONS = {
    "agp": "8.11.1",
    "kotlin": "2.2.0",
    "gradle": "8.13",
    "compileSdk": 36,
    "targetSdk": 36,
}

KOTLIN_KEYWORDS = {
    "as", "break", "class", "continue", "do", "else", "false", "for", "fun", "if", "in",
    "interface", "is", "null", "object", "package", "return", "super", "this", "throw",
    "true", "try", "typealias", "typeof", "val", "var", "when", "while",
}

ARCH_DIRS = {
    "mvvm": [
        "app", "navigation", "core/network", "core/network/services", "core/storage", "core/util",
        "designsystem/theme", "designsystem/components",
    ],
    "mvi": [
        "app", "navigation", "core/mvi", "core/network", "core/network/services", "core/storage",
        "core/util", "designsystem/theme", "designsystem/components",
    ],
    "clean-mvvm": [
        "app", "di", "navigation", "core/network", "core/storage", "core/util",
        "designsystem/theme", "designsystem/components",
        "domain/model", "domain/repository", "domain/usecase",
        "data/remote", "data/remote/dto", "data/mapper", "data/repository",
    ],
}

FEATURE_ROOT = {"mvvm": "feature", "mvi": "feature", "clean-mvvm": "presentation"}

# ---------------------------------------------------------------- templates

SETTINGS = """pluginManagement {
    repositories {
        google {
            content {
                includeGroupByRegex("com\\\\.android.*")
                includeGroupByRegex("com\\\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "%(name)s"
include(":app")
"""

ROOT_BUILD = """// Top-level build file. Plugin versions live in gradle/libs.versions.toml.
plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.android) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.kotlin.serialization) apply false
}
"""

GRADLE_PROPERTIES = """# Templates written without a build; verified on first project build (v2.0.0).
org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=true
android.nonTransitiveRClass=true
kotlin.code.style=official
"""

WRAPPER_PROPERTIES = """distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\\://services.gradle.org/distributions/gradle-%(gradle)s-bin.zip
networkTimeout=10000
validateDistributionUrl=true
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
"""

VERSION_CATALOG = """# Pinned versions for amber-ai-2-ui Android projects. See PLATFORM.md before changing any.
# Templates written without a build; verified on first project build (v2.0.0).
[versions]
agp = "%(agp)s"
kotlin = "%(kotlin)s"
coreKtx = "1.17.0"
activityCompose = "1.10.1"
composeBom = "2025.08.00"
lifecycle = "2.9.1"
navigation = "2.9.0"
kotlinxSerialization = "1.8.1"
coroutines = "1.10.2"
okhttp = "4.12.0"
datastore = "1.1.7"
coil = "3.2.0"
junit = "4.13.2"
turbine = "1.2.0"
androidxTestCore = "1.6.1"
androidxTestRunner = "1.6.2"
androidxTestExtJunit = "1.2.1"
espresso = "3.6.1"

[libraries]
androidx-core-ktx = { group = "androidx.core", name = "core-ktx", version.ref = "coreKtx" }
androidx-activity-compose = { group = "androidx.activity", name = "activity-compose", version.ref = "activityCompose" }
androidx-compose-bom = { group = "androidx.compose", name = "compose-bom", version.ref = "composeBom" }
androidx-compose-ui = { group = "androidx.compose.ui", name = "ui" }
androidx-compose-ui-graphics = { group = "androidx.compose.ui", name = "ui-graphics" }
androidx-compose-ui-tooling = { group = "androidx.compose.ui", name = "ui-tooling" }
androidx-compose-ui-tooling-preview = { group = "androidx.compose.ui", name = "ui-tooling-preview" }
androidx-compose-ui-test-junit4 = { group = "androidx.compose.ui", name = "ui-test-junit4" }
androidx-compose-ui-test-manifest = { group = "androidx.compose.ui", name = "ui-test-manifest" }
androidx-compose-foundation = { group = "androidx.compose.foundation", name = "foundation" }
androidx-compose-material3 = { group = "androidx.compose.material3", name = "material3" }
androidx-lifecycle-runtime-ktx = { group = "androidx.lifecycle", name = "lifecycle-runtime-ktx", version.ref = "lifecycle" }
androidx-lifecycle-runtime-compose = { group = "androidx.lifecycle", name = "lifecycle-runtime-compose", version.ref = "lifecycle" }
androidx-lifecycle-viewmodel-compose = { group = "androidx.lifecycle", name = "lifecycle-viewmodel-compose", version.ref = "lifecycle" }
androidx-navigation-compose = { group = "androidx.navigation", name = "navigation-compose", version.ref = "navigation" }
androidx-datastore-preferences = { group = "androidx.datastore", name = "datastore-preferences", version.ref = "datastore" }
kotlinx-serialization-json = { group = "org.jetbrains.kotlinx", name = "kotlinx-serialization-json", version.ref = "kotlinxSerialization" }
kotlinx-coroutines-android = { group = "org.jetbrains.kotlinx", name = "kotlinx-coroutines-android", version.ref = "coroutines" }
kotlinx-coroutines-test = { group = "org.jetbrains.kotlinx", name = "kotlinx-coroutines-test", version.ref = "coroutines" }
okhttp = { group = "com.squareup.okhttp3", name = "okhttp", version.ref = "okhttp" }
okhttp-mockwebserver = { group = "com.squareup.okhttp3", name = "mockwebserver", version.ref = "okhttp" }
coil-compose = { group = "io.coil-kt.coil3", name = "coil-compose", version.ref = "coil" }
coil-svg = { group = "io.coil-kt.coil3", name = "coil-svg", version.ref = "coil" }
coil-network-okhttp = { group = "io.coil-kt.coil3", name = "coil-network-okhttp", version.ref = "coil" }
junit = { group = "junit", name = "junit", version.ref = "junit" }
turbine = { group = "app.cash.turbine", name = "turbine", version.ref = "turbine" }
androidx-test-core-ktx = { group = "androidx.test", name = "core-ktx", version.ref = "androidxTestCore" }
androidx-test-runner = { group = "androidx.test", name = "runner", version.ref = "androidxTestRunner" }
androidx-test-ext-junit = { group = "androidx.test.ext", name = "junit", version.ref = "androidxTestExtJunit" }
androidx-espresso-core = { group = "androidx.test.espresso", name = "espresso-core", version.ref = "espresso" }

[plugins]
android-application = { id = "com.android.application", version.ref = "agp" }
kotlin-android = { id = "org.jetbrains.kotlin.android", version.ref = "kotlin" }
kotlin-compose = { id = "org.jetbrains.kotlin.plugin.compose", version.ref = "kotlin" }
kotlin-serialization = { id = "org.jetbrains.kotlin.plugin.serialization", version.ref = "kotlin" }
"""

APP_BUILD = """import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "%(package)s"
    compileSdk = %(compileSdk)d

    defaultConfig {
        applicationId = "%(package)s"
        minSdk = %(minSdk)d
        targetSdk = %(targetSdk)d
        versionCode = 1
        versionName = "1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        // Phase 3 sets these: USE_MOCK_API = true when no API docs were provided, otherwise false
        // with API_BASE_URL from the docs (mock stays available through the use_mock_api extra).
        buildConfigField("boolean", "USE_MOCK_API", "true")
        buildConfigField("String", "API_BASE_URL", "\\"https://api.example.com/\\"")
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
        animationsDisabled = true
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.foundation)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.okhttp)
    // Remote images / remote SVGs only (ask before adding; see PLATFORM.md "Assets"):
    // implementation(libs.coil.compose)
    // implementation(libs.coil.network.okhttp)
    // implementation(libs.coil.svg)

    debugImplementation(libs.androidx.compose.ui.tooling)
    debugImplementation(libs.androidx.compose.ui.test.manifest)

    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.turbine)
    testImplementation(libs.okhttp.mockwebserver)

    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.test.core.ktx)
    androidTestImplementation(libs.androidx.test.ext.junit)
    androidTestImplementation(libs.androidx.test.runner)
    androidTestImplementation(libs.androidx.espresso.core)
}
"""

PROGUARD = """# Release builds are not minified by default (isMinifyEnabled = false).
# If you enable R8, keep kotlinx.serialization @Serializable classes (DTOs and navigation routes).
"""

GITIGNORE = """*.iml
.gradle/
/local.properties
/.idea/
.DS_Store
/build/
/app/build/
/captures/
.externalNativeBuild/
.cxx/
"""

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.INTERNET" />

    <!-- allowBackup=false: the Keystore key that encrypts the token is never backed up,
         so a restored ciphertext could not be decrypted anyway. -->
    <application
        android:name=".MainApplication"
        android:allowBackup="false"
        android:label="@string/app_name"
        android:supportsRtl="true"
        android:theme="@style/Theme.%(name)s">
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
"""

DEBUG_MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<!-- Debug only: allows http:// API base URLs such as http://10.0.2.2:8080/ (the host machine
     seen from the emulator). Release builds keep the platform default (HTTPS only). -->
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:usesCleartextTraffic="true" />
</manifest>
"""

STRINGS = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">%(name)s</string>
</resources>
"""

THEMES = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- Window theme only (shown before Compose draws). Colours come from AppTheme in Compose.
         Set android:windowBackground to the measured background token to avoid a flash. -->
    <style name="Theme.%(name)s" parent="android:Theme.Material.Light.NoActionBar" />
</resources>
"""

THEMES_NIGHT = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="Theme.%(name)s" parent="android:Theme.Material.NoActionBar" />
</resources>
"""

MAIN_ACTIVITY = """package %(package)s

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import %(package)s.app.AppRoot
import %(package)s.app.LaunchOptions

// Phase 4 replaces the body with the architecture reference version
// (container from MainApplication, AppRoot(container)).
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        val options = LaunchOptions.from(intent)
        setContent { AppRoot(options) }
    }
}
"""

MAIN_APPLICATION = """package %(package)s

import android.app.Application

// Phase 4 adds the composition root here (see the architecture reference):
// fun container(options: LaunchOptions): AppContainer
class MainApplication : Application()
"""

APP_ROOT = """package %(package)s.app

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId

/** Placeholder root. Replace with the architecture reference's AppRoot (theme + NavHost). */
@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun AppRoot(options: LaunchOptions) {
    MaterialTheme {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .semantics { testTagsAsResourceId = true }
                .safeDrawingPadding(),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "%(name)s" + (options.startRoute?.let { " ($it)" } ?: ""),
                modifier = Modifier.testTag("root.placeholder"),
            )
        }
    }
}
"""

LAUNCH_OPTIONS = """package %(package)s.app

import android.content.Intent
import %(package)s.BuildConfig

/**
 * Debug launch options, the Android equivalent of the iOS launch arguments.
 * Passed as Intent extras: `adb shell am start -n <pkg>/.MainActivity --ez use_mock_api true
 * --es start_route home --es mock_scenario auth_login=invalid_credentials --ez ui_testing true`,
 * or `ActivityScenario.launch(intent)` in instrumented tests. Ignored in release builds.
 */
data class LaunchOptions(
    val useMockApi: Boolean = false,
    val apiBaseUrl: String? = null,
    val mockScenarios: Map<String, String> = emptyMap(),
    val isUiTesting: Boolean = false,
    val startRoute: String? = null,
) {
    companion object {
        const val EXTRA_USE_MOCK_API = "use_mock_api"
        const val EXTRA_API_BASE_URL = "api_base_url"
        const val EXTRA_MOCK_SCENARIO = "mock_scenario"
        const val EXTRA_UI_TESTING = "ui_testing"
        const val EXTRA_START_ROUTE = "start_route"

        fun from(intent: Intent?, allowOverrides: Boolean = BuildConfig.DEBUG): LaunchOptions {
            val extras = intent?.extras
            if (extras == null || !allowOverrides) return LaunchOptions()
            return LaunchOptions(
                useMockApi = flag(extras.get(EXTRA_USE_MOCK_API)),
                apiBaseUrl = extras.getString(EXTRA_API_BASE_URL)?.takeIf { it.isNotBlank() },
                mockScenarios = parseScenarios(extras.getString(EXTRA_MOCK_SCENARIO)),
                isUiTesting = flag(extras.get(EXTRA_UI_TESTING)),
                startRoute = extras.getString(EXTRA_START_ROUTE)?.takeIf { it.isNotBlank() },
            )
        }

        /** Accepts `--ez key true` (Boolean) and `--es key true` (String). */
        private fun flag(value: Any?): Boolean = when (value) {
            is Boolean -> value
            is String -> value.equals("true", ignoreCase = true) || value == "1"
            else -> false
        }

        /** "auth_login=invalid_credentials,accounts=empty" -> map of mockFile to scenario. */
        fun parseScenarios(value: String?): Map<String, String> =
            value.orEmpty().split(',')
                .map { it.trim() }
                .filter { it.isNotEmpty() }
                .mapNotNull { pair ->
                    val parts = pair.split('=', limit = 2)
                    if (parts.size == 2 && parts[0].isNotBlank() && parts[1].isNotBlank()) {
                        parts[0].trim() to parts[1].trim()
                    } else {
                        null
                    }
                }
                .toMap()
    }
}
"""

LAUNCH_OPTIONS_TEST = """package %(package)s.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LaunchOptionsTest {
    @Test
    fun parseScenariosReadsCommaSeparatedPairs() {
        val result = LaunchOptions.parseScenarios("auth_login=invalid_credentials, accounts=empty")
        assertEquals(mapOf("auth_login" to "invalid_credentials", "accounts" to "empty"), result)
    }

    @Test
    fun parseScenariosIgnoresMalformedEntries() {
        assertTrue(LaunchOptions.parseScenarios("broken,=x,y=").isEmpty())
        assertTrue(LaunchOptions.parseScenarios(null).isEmpty())
    }
}
"""

MAIN_DISPATCHER_RULE = """package %(package)s.testutil

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.TestDispatcher
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.rules.TestWatcher
import org.junit.runner.Description

/** Replaces Dispatchers.Main (used by viewModelScope) in JVM unit tests. runTest shares its scheduler. */
@OptIn(ExperimentalCoroutinesApi::class)
class MainDispatcherRule(
    val dispatcher: TestDispatcher = UnconfinedTestDispatcher(),
) : TestWatcher() {
    override fun starting(description: Description) {
        Dispatchers.setMain(dispatcher)
    }

    override fun finished(description: Description) {
        Dispatchers.resetMain()
    }
}
"""

APP_LAUNCH_TEST = """package %(package)s

import android.content.Intent
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import %(package)s.app.LaunchOptions
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Smoke test for the placeholder root. Delete or replace it once AppRoot is implemented. */
@RunWith(AndroidJUnit4::class)
class AppLaunchTest {
    @get:Rule
    val composeRule = createEmptyComposeRule()

    @Test
    fun appLaunchesWithMockApi() {
        val intent = Intent(ApplicationProvider.getApplicationContext(), MainActivity::class.java)
            .putExtra(LaunchOptions.EXTRA_USE_MOCK_API, true)
            .putExtra(LaunchOptions.EXTRA_UI_TESTING, true)
        ActivityScenario.launch<MainActivity>(intent).use {
            composeRule.onNodeWithTag("root.placeholder").assertIsDisplayed()
        }
    }
}
"""

# ---------------------------------------------------------------- helpers


class Writer:
    def __init__(self, root, force_gradle):
        self.root = root
        self.force_gradle = force_gradle
        self.created, self.skipped, self.rewritten = [], [], []

    def write(self, rel, content, gradle=False):
        path = os.path.join(self.root, rel)
        exists = os.path.exists(path)
        if exists and not (gradle and self.force_gradle):
            self.skipped.append(rel)
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        (self.rewritten if exists else self.created).append(rel)

    def mkdir(self, rel, keep=True):
        path = os.path.join(self.root, rel)
        os.makedirs(path, exist_ok=True)
        if keep:
            keep_file = os.path.join(path, ".gitkeep")
            if not os.path.exists(keep_file) and not any(n for n in os.listdir(path) if n != ".gitkeep"):
                open(keep_file, "w").close()


def feature_package(name):
    pkg = re.sub(r"[^A-Za-z0-9]", "", name).lower()
    if not pkg or pkg[0].isdigit():
        sys.exit("Invalid feature name: %r" % name)
    if pkg in KOTLIN_KEYWORDS:
        pkg += "feature"
    return pkg


def find_sdk():
    for candidate in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                      os.path.expanduser("~/Library/Android/sdk"), os.path.expanduser("~/Android/Sdk")):
        if candidate and os.path.isdir(os.path.join(candidate, "platforms")):
            return candidate
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="Project / app name, e.g. ShopApp")
    ap.add_argument("--package", required=True, help="applicationId and namespace, e.g. com.example.shop")
    ap.add_argument("--dir", required=True, help="Project root to create (e.g. <out>/Application)")
    ap.add_argument("--arch", choices=sorted(ARCH_DIRS), default="mvvm")
    ap.add_argument("--features", default="", help='Comma-separated, e.g. "Login,Home"')
    ap.add_argument("--min-sdk", type=int, default=26)
    ap.add_argument("--force-gradle", action="store_true", help="Rewrite Gradle build files only (never sources)")
    args = ap.parse_args()

    if not re.match(r"^[A-Za-z][A-Za-z0-9 _-]*$", args.name):
        sys.exit("--name must start with a letter and contain letters, digits, spaces, _ or -")
    style_name = re.sub(r"[^A-Za-z0-9]", "", args.name)
    pkg = args.package
    if not re.match(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$", pkg):
        sys.exit("--package must look like com.example.shop (lowercase segments, at least two)")
    bad = [s for s in pkg.split(".") if s in KOTLIN_KEYWORDS]
    if bad:
        sys.exit("--package segment(s) %s are Kotlin keywords" % ", ".join(bad))
    if args.min_sdk < 24:
        sys.exit("--min-sdk below 24 is not supported (VectorDrawable gradients, java.time, Keystore AES-GCM)")
    features = [f.strip() for f in args.features.split(",") if f.strip()]

    values = {"name": args.name, "style": style_name, "package": pkg, "minSdk": args.min_sdk}
    values.update(VERSIONS)
    values["name"] = args.name
    root = os.path.abspath(args.dir)
    w = Writer(root, args.force_gradle)
    src = "app/src/main/java/" + pkg.replace(".", "/")
    test = "app/src/test/java/" + pkg.replace(".", "/")
    atest = "app/src/androidTest/java/" + pkg.replace(".", "/")

    # Gradle files
    w.write("settings.gradle.kts", SETTINGS % values, gradle=True)
    w.write("build.gradle.kts", ROOT_BUILD, gradle=True)
    w.write("gradle.properties", GRADLE_PROPERTIES, gradle=True)
    w.write("gradle/libs.versions.toml", VERSION_CATALOG % values, gradle=True)
    w.write("gradle/wrapper/gradle-wrapper.properties", WRAPPER_PROPERTIES % values, gradle=True)
    w.write("app/build.gradle.kts", APP_BUILD % values, gradle=True)
    w.write("app/proguard-rules.pro", PROGUARD)
    w.write(".gitignore", GITIGNORE)
    sdk = find_sdk()
    if sdk:
        w.write("local.properties", "sdk.dir=%s\n" % sdk.replace("\\", "\\\\").replace(":", "\\:"))

    # Manifest, resources
    theme_values = dict(values, name=style_name)
    w.write("app/src/main/AndroidManifest.xml", MANIFEST % theme_values)
    w.write("app/src/debug/AndroidManifest.xml", DEBUG_MANIFEST)
    w.write("app/src/main/res/values/strings.xml", STRINGS % {"name": args.name.replace("&", "&amp;").replace("<", "&lt;")})
    w.write("app/src/main/res/values/themes.xml", THEMES % theme_values)
    w.write("app/src/main/res/values-night/themes.xml", THEMES_NIGHT % theme_values)
    w.mkdir("app/src/main/res/font", keep=False)      # no placeholder file: res/ folders accept resources only
    w.mkdir("app/src/main/res/drawable", keep=False)
    w.mkdir("app/src/main/assets/mockdata")           # dotfiles are ignored by the asset packager

    # Sources
    w.write(src + "/MainActivity.kt", MAIN_ACTIVITY % values)
    w.write(src + "/MainApplication.kt", MAIN_APPLICATION % values)
    w.write(src + "/app/AppRoot.kt", APP_ROOT % values)
    w.write(src + "/app/LaunchOptions.kt", LAUNCH_OPTIONS % values)
    for rel in ARCH_DIRS[args.arch]:
        w.mkdir(src + "/" + rel)
    feature_root = FEATURE_ROOT[args.arch]
    feature_pkgs = [feature_package(f) for f in features]
    for fp in feature_pkgs:
        w.mkdir("%s/%s/%s" % (src, feature_root, fp))
        w.mkdir("%s/%s/%s" % (test, feature_root, fp))
    if args.arch == "clean-mvvm":
        w.mkdir(test + "/domain/usecase")
        w.mkdir(test + "/data")

    # Tests
    w.write(test + "/app/LaunchOptionsTest.kt", LAUNCH_OPTIONS_TEST % values)
    w.write(test + "/testutil/MainDispatcherRule.kt", MAIN_DISPATCHER_RULE % values)
    w.write(atest + "/AppLaunchTest.kt", APP_LAUNCH_TEST % values)

    print("Project: %s (arch %s, package %s, minSdk %d, compileSdk/targetSdk %d)" % (
        root, args.arch, pkg, args.min_sdk, VERSIONS["compileSdk"]))
    for label, items in (("created", w.created), ("rewritten (--force-gradle)", w.rewritten),
                         ("kept existing", w.skipped)):
        if items:
            print("%s (%d):" % (label, len(items)))
            for item in items:
                print("  " + item)
    if feature_pkgs:
        print("feature packages: %s" % ", ".join("%s.%s.%s" % (pkg, feature_root, f) for f in feature_pkgs))
    if not sdk:
        print("WARNING: no Android SDK found; create local.properties with sdk.dir=<path to sdk>", file=sys.stderr)

    wrapper_ok = os.path.exists(os.path.join(root, "gradle/wrapper/gradle-wrapper.jar"))
    dists = os.path.expanduser("~/.gradle/wrapper/dists/gradle-%s-bin" % VERSIONS["gradle"])
    print("""
Next steps
1. Gradle wrapper (%(state)s). The plugin does not ship gradlew / gradle-wrapper.jar.
   ASK THE USER before anything below that downloads.
   a) No download, if Gradle %(gradle)s is already unpacked in %(dists)s
      or `gradle` is on PATH: generate the wrapper in an empty folder (so no plugins resolve), then copy it:
        tmp=$(mktemp -d) && touch "$tmp/settings.gradle" && (cd "$tmp" && <gradle> wrapper --gradle-version %(gradle)s --distribution-type bin --offline)
        cp "$tmp/gradlew" "$tmp/gradlew.bat" %(root)s/ && cp "$tmp/gradle/wrapper/gradle-wrapper.jar" %(root)s/gradle/wrapper/
   b) Download (~60 KB) the wrapper files of the same Gradle release, then verify the jar:
        https://raw.githubusercontent.com/gradle/gradle/v%(gradle)s.0/gradlew  (+ gradlew.bat, gradle/wrapper/gradle-wrapper.jar)
        shasum -a 256 gradle/wrapper/gradle-wrapper.jar   # compare with
        https://services.gradle.org/distributions/gradle-%(gradle)s-wrapper.jar.sha256
   c) The first ./gradlew run downloads the Gradle distribution (~135 MB) unless it is in ~/.gradle,
      plus AGP/Compose/AndroidX dependencies (about 1-2 GB in ~/.gradle/caches). Check free disk space first.
2. chmod +x gradlew && ./gradlew assembleDebug
3. ./gradlew testDebugUnitTest
4. Boot the emulator, then ./gradlew connectedDebugAndroidTest:
     ~/Library/Android/sdk/emulator/emulator -avd Pixel_7 -no-snapshot-save &
     adb wait-for-device && adb shell getprop sys.boot_completed   # 1 when ready
5. Install and open on a route with the mock API:
     adb install -r app/build/outputs/apk/debug/app-debug.apk
     adb shell am start -S -n %(pkg)s/.MainActivity --ez use_mock_api true --es start_route home
""" % {"state": "present" if wrapper_ok else "missing", "gradle": VERSIONS["gradle"], "dists": dists,
       "root": root, "pkg": pkg})


if __name__ == "__main__":
    main()
