# Shared foundation (Compose Multiplatform, all architectures)

> Status: **Templates written without a build; verified on first project build (v2.0.0).**

These files are the same for every architecture. Headers follow the grammar in `PLATFORM.md`:
`// File: core/x/Y.kt` is `commonMain` under the package path, `androidMain:` / `iosMain:` /
`commonTest:` / `androidInstrumentedTest:` name another source set, and a leading `/` means a
project-root path. `com.example.demo` / `DemoApp` are replaced by the real package and name.
Replace every sample value with the measured value from `Design_System.md`.

Conventions:
- Kotlin 2.2, Compose Multiplatform 1.8, `StateFlow` UI state, coroutines, manual DI.
- Test tags: `Modifier.testTag("<screen>.<element>")` (`login.email`, `login.submit`, `home.greeting`).
- Debug options (debug builds only): Android intent extras `use_mock_api`, `api_base_url`,
  `mock_scenario`, `ui_testing`, `start_route`. iOS launch arguments `-use-mock-api`,
  `-api-base-url <url>`, `-mock-scenario <mockFile>=<scenario>`, `-ui-testing`, `-start-route <route>`.
- `App.kt` uses `AppDependencies` and `AppNavHost` from the architecture file. `clean-mvvm.md`
  replaces `App.kt` with a version that uses `di/AppContainer`.

## Platform context and launch options

```kotlin
// File: app/PlatformContext.kt
package com.example.demo.app

/**
 * Handle passed to platform factories (token store, launch options).
 * Android: the Activity (it is a Context). iOS: [PlatformContext] INSTANCE.
 */
expect abstract class PlatformContext
```

```kotlin
// File: androidMain:app/PlatformContext.android.kt
package com.example.demo.app

actual typealias PlatformContext = android.content.Context
```

```kotlin
// File: iosMain:app/PlatformContext.ios.kt
package com.example.demo.app

actual abstract class PlatformContext private constructor() {
    companion object INSTANCE : PlatformContext()
}
```

```kotlin
// File: app/LaunchOptions.kt
package com.example.demo.app

/** Debug/test switches for one launch. Release builds always get [Default]. */
data class LaunchOptions(
    val useMockApi: Boolean = false,
    val apiBaseUrl: String? = null,
    val mockScenarios: Map<String, String> = emptyMap(),
    val isUiTesting: Boolean = false,
    val startRoute: String? = null,
) {
    companion object {
        val Default = LaunchOptions()

        /** ["auth_login=invalid_credentials", "a=b,c=d"] → {auth_login: invalid_credentials, a: b, c: d}. */
        fun parseScenarios(values: List<String>): Map<String, String> =
            values.flatMap { it.split(',') }
                .mapNotNull { pair ->
                    val parts = pair.split('=', limit = 2).map { it.trim() }
                    if (parts.size == 2 && parts[0].isNotEmpty() && parts[1].isNotEmpty()) parts[0] to parts[1] else null
                }
                .toMap()

        /** iOS-style arguments: -use-mock-api, -api-base-url <url>, -mock-scenario <f>=<s> (repeatable), -ui-testing, -start-route <r>. */
        fun fromArguments(arguments: List<String>): LaunchOptions {
            fun valuesAfter(flag: String): List<String> =
                arguments.indices.filter { arguments[it] == flag && it + 1 < arguments.size }.map { arguments[it + 1] }
            return LaunchOptions(
                useMockApi = "-use-mock-api" in arguments,
                apiBaseUrl = valuesAfter("-api-base-url").lastOrNull(),
                mockScenarios = parseScenarios(valuesAfter("-mock-scenario")),
                isUiTesting = "-ui-testing" in arguments,
                startRoute = valuesAfter("-start-route").lastOrNull(),
            )
        }
    }
}

/** Reads this launch's debug options (Android intent extras, iOS process arguments). */
expect fun readLaunchOptions(context: PlatformContext): LaunchOptions
```

```kotlin
// File: androidMain:app/LaunchOptions.android.kt
package com.example.demo.app

import android.app.Activity
import android.content.pm.ApplicationInfo
import android.os.Bundle

/**
 * `adb shell am start -n <appId>/.MainActivity --ez use_mock_api true --es start_route home
 *  --es mock_scenario auth_login=invalid_credentials --ez ui_testing true --es api_base_url https://…`
 * Ignored in non-debuggable builds: the launcher activity is exported, so any app could send extras.
 */
actual fun readLaunchOptions(context: PlatformContext): LaunchOptions {
    val debuggable = (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
    if (!debuggable) return LaunchOptions.Default
    val extras: Bundle = (context as? Activity)?.intent?.extras ?: return LaunchOptions.Default
    return LaunchOptions(
        useMockApi = extras.flag("use_mock_api"),
        apiBaseUrl = extras.text("api_base_url"),
        mockScenarios = LaunchOptions.parseScenarios(listOfNotNull(extras.text("mock_scenario"))),
        isUiTesting = extras.flag("ui_testing"),
        startRoute = extras.text("start_route"),
    )
}

/** Accepts `--ez key true` as well as `--es key true`. */
@Suppress("DEPRECATION")
private fun Bundle.flag(key: String): Boolean = when (val value = get(key)) {
    is Boolean -> value
    is String -> value.equals("true", ignoreCase = true) || value == "1"
    is Int -> value != 0
    else -> false
}

@Suppress("DEPRECATION")
private fun Bundle.text(key: String): String? = get(key)?.toString()?.takeIf { it.isNotBlank() }
```

```kotlin
// File: iosMain:app/LaunchOptions.ios.kt
package com.example.demo.app

import kotlin.experimental.ExperimentalNativeApi
import kotlin.native.Platform
import platform.Foundation.NSProcessInfo

/** `xcrun simctl launch <udid> <bundle id> -use-mock-api -start-route home` (as capture_sim_screens.py does). */
@OptIn(ExperimentalNativeApi::class)
actual fun readLaunchOptions(context: PlatformContext): LaunchOptions {
    if (!Platform.isDebugBinary) return LaunchOptions.Default
    val arguments = NSProcessInfo.processInfo.arguments.map { it.toString() }
    return LaunchOptions.fromArguments(arguments)
}
```

## Networking

```kotlin
// File: core/network/Endpoint.kt
package com.example.demo.core.network

import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

enum class HttpMethod { GET, POST, PUT, PATCH, DELETE }

/**
 * One API call. [mockFile] names composeResources/files/mockdata/<mockFile>.json, which MockApiClient serves.
 * Build [body] with `jsonBody(dto)`.
 */
class Endpoint<T>(
    val path: String,
    val responseSerializer: KSerializer<T>,
    val mockFile: String,
    val method: HttpMethod = HttpMethod.GET,
    val query: Map<String, String> = emptyMap(),
    val headers: Map<String, String> = emptyMap(),
    val body: JsonElement? = null,
    val requiresAuth: Boolean = true,
)

/** Use for 204 / ignored bodies. */
@Serializable
class EmptyResponse
```

```kotlin
// File: core/network/ApiException.kt
package com.example.demo.core.network

import kotlinx.serialization.Serializable

/** Use the design's own error copy wherever the HTML shows one. */
sealed class ApiException(message: String) : Exception(message) {
    class Unauthorized : ApiException("Your session has expired. Please sign in again.")
    data class Http(val status: Int, val serverMessage: String?) :
        ApiException(serverMessage ?: "Something went wrong. Please try again.")
    class Decoding(val detail: String) : ApiException("We received an unexpected response.")
    class Transport(val detail: String) : ApiException("Check your internet connection and try again.")
    class MockNotFound(val name: String) : ApiException("Mock data $name.json not found.")
}

/** Server error body (matches the error model in the API report / proposed spec). */
@Serializable
data class ServerErrorBody(val code: String? = null, val message: String? = null)

/** Text for the UI, from any failure. */
fun Throwable.userMessage(): String =
    (this as? ApiException)?.message ?: "Something went wrong. Please try again."
```

```kotlin
// File: core/network/ApiJson.kt
package com.example.demo.core.network

import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.encodeToJsonElement

/** One JSON configuration for requests, responses and mock files. */
val ApiJson: Json = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
}

/** Request body helper: `body = jsonBody(LoginRequest(email, password))`. */
inline fun <reified B> jsonBody(value: B): JsonElement = ApiJson.encodeToJsonElement(value)

internal fun <T> Json.decodeResponse(serializer: KSerializer<T>, text: String): T {
    if (serializer.descriptor.serialName == EmptyResponse.serializer().descriptor.serialName) {
        @Suppress("UNCHECKED_CAST")
        return EmptyResponse() as T
    }
    return try {
        decodeFromString(serializer, text)
    } catch (e: IllegalArgumentException) { // includes SerializationException
        throw ApiException.Decoding(e.message ?: e.toString())
    }
}

internal fun Json.serverMessage(text: String): String? =
    runCatching { decodeFromString(ServerErrorBody.serializer(), text).message }.getOrNull()
```

```kotlin
// File: core/network/ApiClient.kt
package com.example.demo.core.network

interface ApiClient {
    suspend fun <T> send(endpoint: Endpoint<T>): T
}
```

```kotlin
// File: core/network/HttpClientFactory.kt
package com.example.demo.core.network

import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig

/** OkHttp on Android, Darwin (NSURLSession) on iOS. */
expect fun createHttpClient(config: HttpClientConfig<*>.() -> Unit = {}): HttpClient
```

```kotlin
// File: androidMain:core/network/HttpClientFactory.android.kt
package com.example.demo.core.network

import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig
import io.ktor.client.engine.okhttp.OkHttp

actual fun createHttpClient(config: HttpClientConfig<*>.() -> Unit): HttpClient =
    HttpClient(OkHttp) { config() }
```

```kotlin
// File: iosMain:core/network/HttpClientFactory.ios.kt
package com.example.demo.core.network

import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig
import io.ktor.client.engine.darwin.Darwin

actual fun createHttpClient(config: HttpClientConfig<*>.() -> Unit): HttpClient =
    HttpClient(Darwin) { config() }
```

```kotlin
// File: core/network/KtorApiClient.kt
package com.example.demo.core.network

import com.example.demo.core.storage.TokenStore
import io.ktor.client.HttpClient
import io.ktor.client.request.accept
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.request
import io.ktor.client.request.setBody
import io.ktor.client.request.url
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.content.TextContent
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import io.ktor.http.HttpMethod as KtorHttpMethod

class KtorApiClient(
    private val baseUrl: String,
    private val tokenStore: TokenStore,
    private val httpClient: HttpClient = createHttpClient(),
    private val json: Json = ApiJson,
) : ApiClient {

    override suspend fun <T> send(endpoint: Endpoint<T>): T {
        val (status, text) = try {
            val response: HttpResponse = httpClient.request {
                method = endpoint.method.toKtor()
                url(baseUrl.trimEnd('/') + "/" + endpoint.path.trimStart('/'))
                endpoint.query.forEach { (key, value) -> parameter(key, value) }
                accept(ContentType.Application.Json)
                endpoint.headers.forEach { (key, value) -> header(key, value) }
                if (endpoint.requiresAuth) {
                    tokenStore.accessToken?.let { header(HttpHeaders.Authorization, "Bearer $it") }
                }
                endpoint.body?.let { body ->
                    setBody(TextContent(json.encodeToString(JsonElement.serializer(), body), ContentType.Application.Json))
                }
            }
            response.status.value to response.bodyAsText()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            throw ApiException.Transport(e.message ?: e.toString())
        }

        when {
            status in 200..299 -> Unit
            // Expired session. A failed login (public endpoint) falls through to Http with the server message.
            status == 401 && endpoint.requiresAuth -> throw ApiException.Unauthorized()
            else -> throw ApiException.Http(status, json.serverMessage(text))
        }
        return json.decodeResponse(endpoint.responseSerializer, text)
    }

    private fun HttpMethod.toKtor(): KtorHttpMethod = when (this) {
        HttpMethod.GET -> KtorHttpMethod.Get
        HttpMethod.POST -> KtorHttpMethod.Post
        HttpMethod.PUT -> KtorHttpMethod.Put
        HttpMethod.PATCH -> KtorHttpMethod.Patch
        HttpMethod.DELETE -> KtorHttpMethod.Delete
    }
}
```

```kotlin
// File: core/network/MockApiClient.kt
package com.example.demo.core.network

import com.example.demo.generated.resources.Res
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import org.jetbrains.compose.resources.ExperimentalResourceApi
import kotlin.time.Duration
import kotlin.time.Duration.Companion.milliseconds

/**
 * Serves composeResources/files/mockdata/<mockFile>.json after a small delay, so loading states are visible.
 * A scenario (`mock_scenario` extra / `-mock-scenario <mockFile>=<scenario>`) loads <mockFile>__<scenario>.json.
 * A file containing "__httpStatus": 401 (or any non-2xx) simulates that error with its "message".
 */
class MockApiClient(
    private val scenarios: Map<String, String> = emptyMap(),
    private val latency: Duration = 400.milliseconds,
    private val json: Json = ApiJson,
    private val loadFile: suspend (name: String) -> String? = { readMockFile(it) },
) : ApiClient {

    override suspend fun <T> send(endpoint: Endpoint<T>): T {
        if (latency > Duration.ZERO) delay(latency)
        val name = scenarios[endpoint.mockFile]?.let { "${endpoint.mockFile}__$it" } ?: endpoint.mockFile
        val text = loadFile(name) ?: throw ApiException.MockNotFound(name)

        val root = runCatching { json.parseToJsonElement(text) }.getOrNull() as? JsonObject
        val status = (root?.get("__httpStatus") as? JsonPrimitive)?.intOrNull
        if (status != null && status !in 200..299) {
            if (status == 401 && endpoint.requiresAuth) throw ApiException.Unauthorized()
            throw ApiException.Http(status, (root?.get("message") as? JsonPrimitive)?.contentOrNull)
        }
        return json.decodeResponse(endpoint.responseSerializer, text)
    }
}

/** Reads composeResources/files/mockdata/<name>.json, or null when it does not exist. */
@OptIn(ExperimentalResourceApi::class)
suspend fun readMockFile(name: String): String? = try {
    Res.readBytes("files/mockdata/$name.json").decodeToString()
} catch (e: CancellationException) {
    throw e
} catch (e: Exception) {
    null
}
```

```kotlin
// File: core/network/AppEnvironment.kt
package com.example.demo.core.network

import com.example.demo.app.LaunchOptions
import com.example.demo.core.storage.TokenStore

sealed interface AppEnvironment {
    data object Mock : AppEnvironment
    data class Live(val baseUrl: String) : AppEnvironment

    companion object {
        /** Phase 3 sets this: Mock when no API docs were provided, otherwise Live("<base URL from the docs>"). */
        val Default: AppEnvironment = Mock

        /** Launch options win (use_mock_api, api_base_url); otherwise [Default]. */
        fun resolve(options: LaunchOptions): AppEnvironment {
            val baseUrl = options.apiBaseUrl
            return when {
                options.useMockApi -> Mock
                baseUrl != null -> Live(baseUrl)
                else -> Default
            }
        }
    }
}

fun AppEnvironment.makeClient(tokenStore: TokenStore, options: LaunchOptions): ApiClient = when (this) {
    AppEnvironment.Mock -> MockApiClient(scenarios = options.mockScenarios)
    is AppEnvironment.Live -> KtorApiClient(baseUrl = baseUrl, tokenStore = tokenStore)
}
```

## Storage

```kotlin
// File: core/storage/TokenStore.kt
package com.example.demo.core.storage

import com.example.demo.app.PlatformContext
import com.russhwolf.settings.Settings

interface TokenStore {
    var accessToken: String?
}

/** Tests and `ui_testing` launches. */
class InMemoryTokenStore(override var accessToken: String? = null) : TokenStore

/** Backed by an encrypted Settings (see [createSecureTokenStore]). Tokens never go to plain prefs/UserDefaults. */
class SettingsTokenStore(private val settings: Settings) : TokenStore {
    override var accessToken: String?
        get() = settings.getStringOrNull(KEY)
        set(value) {
            if (value == null) settings.remove(KEY) else settings.putString(KEY, value)
        }

    private companion object {
        const val KEY = "access_token"
    }
}

/** Android: EncryptedSharedPreferences. iOS: Keychain. */
expect fun createSecureTokenStore(context: PlatformContext): TokenStore
```

```kotlin
// File: androidMain:core/storage/TokenStore.android.kt
package com.example.demo.core.storage

import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKeys
import com.example.demo.app.PlatformContext
import com.russhwolf.settings.SharedPreferencesSettings

actual fun createSecureTokenStore(context: PlatformContext): TokenStore {
    val masterKeyAlias = MasterKeys.getOrCreate(MasterKeys.AES256_GCM_SPEC)
    val preferences = EncryptedSharedPreferences.create(
        "secure_tokens",
        masterKeyAlias,
        context.applicationContext,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )
    return SettingsTokenStore(SharedPreferencesSettings(preferences))
}
```

```kotlin
// File: iosMain:core/storage/TokenStore.ios.kt
package com.example.demo.core.storage

import com.example.demo.app.PlatformContext
import com.russhwolf.settings.ExperimentalSettingsImplementation
import com.russhwolf.settings.KeychainSettings
import platform.Foundation.NSBundle

@OptIn(ExperimentalSettingsImplementation::class)
actual fun createSecureTokenStore(context: PlatformContext): TokenStore =
    SettingsTokenStore(KeychainSettings(NSBundle.mainBundle.bundleIdentifier ?: "app"))
```

```kotlin
// File: core/storage/ThemePreferences.kt
package com.example.demo.core.storage

import com.russhwolf.settings.Settings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

enum class ThemeMode { SYSTEM, LIGHT, DARK }

/** The user's appearance override, persisted (SharedPreferences / NSUserDefaults). */
class ThemePreferences(private val settings: Settings) {
    private val _mode = MutableStateFlow(read())
    val mode: StateFlow<ThemeMode> = _mode.asStateFlow()

    fun set(mode: ThemeMode) {
        settings.putString(KEY, mode.name)
        _mode.value = mode
    }

    private fun read(): ThemeMode =
        settings.getStringOrNull(KEY)?.let { stored -> ThemeMode.entries.firstOrNull { it.name == stored } }
            ?: ThemeMode.SYSTEM

    private companion object {
        const val KEY = "theme_mode"
    }
}
```

```kotlin
// File: core/util/Validators.kt
package com.example.demo.core.util

/** Messages are copied verbatim from the HTML validation states (Screen_Specifications.md). */
object Validators {
    private val emailPattern = Regex("^[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}$", RegexOption.IGNORE_CASE)

    fun email(value: String): String? {
        val trimmed = value.trim()
        if (trimmed.isEmpty()) return "Please enter your email"
        return if (emailPattern.matches(trimmed)) null else "Please enter a valid email"
    }

    fun password(value: String): String? =
        if (value.length < 8) "Password must be at least 8 characters" else null
}
```

## Design system

```kotlin
// File: designsystem/theme/AppColors.kt
package com.example.demo.designsystem.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.LinearGradientShader
import androidx.compose.ui.graphics.Shader
import androidx.compose.ui.graphics.ShaderBrush
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

/** Values from Documentation/Design_System.md (measured in the browser). Never approximate. */
@Immutable
data class AppColors(
    val primary: Color,
    val onPrimary: Color,
    val background: Color,
    val surface: Color,
    val textPrimary: Color,
    val textSecondary: Color,
    val border: Color,
    val error: Color,
    val isDark: Boolean,
)

val LightAppColors = AppColors(
    primary = Color(0xFF1A73E8),
    onPrimary = Color(0xFFFFFFFF),
    background = Color(0xFFF7F8FA),
    surface = Color(0xFFFFFFFF),
    textPrimary = Color(0xFF1F2937),
    textSecondary = Color(0xFF6B7280),
    border = Color(0xFFE5E7EB),
    error = Color(0xFFD93025),
    isDark = false,
)

/** Only from the HTML's dark mode (prefers-color-scheme / theme toggle). Without one: `LightAppColors`. */
val DarkAppColors = AppColors(
    primary = Color(0xFF8AB4F8),
    onPrimary = Color(0xFF0B1220),
    background = Color(0xFF0B1220),
    surface = Color(0xFF111827),
    textPrimary = Color(0xFFF9FAFB),
    textSecondary = Color(0xFF9CA3AF),
    border = Color(0xFF374151),
    error = Color(0xFFF28B82),
    isDark = true,
)

val LocalAppColors = staticCompositionLocalOf { LightAppColors }

/**
 * CSS `linear-gradient(<angle>deg, …)`, exact for any box size: 0deg points up, 90deg right,
 * and the gradient line length is |w·sin a| + |h·cos a| as in CSS.
 */
class CssLinearGradient(
    private val angleDegrees: Float,
    private val stops: List<Pair<Float, Color>>,
) : ShaderBrush() {
    override fun createShader(size: Size): Shader {
        val radians = angleDegrees * PI / 180.0
        val dx = sin(radians).toFloat()
        val dy = -cos(radians).toFloat()
        val half = (abs(size.width * dx) + abs(size.height * dy)) / 2f
        val center = Offset(size.width / 2f, size.height / 2f)
        return LinearGradientShader(
            from = center - Offset(dx * half, dy * half),
            to = center + Offset(dx * half, dy * half),
            colors = stops.map { it.second },
            colorStops = stops.map { it.first },
        )
    }
}

object AppGradients {
    /** CSS: linear-gradient(135deg, #1A73E8 0%, #6C5CE7 100%) */
    val balanceCard = CssLinearGradient(135f, listOf(0f to Color(0xFF1A73E8), 1f to Color(0xFF6C5CE7)))
}
```

```kotlin
// File: designsystem/theme/AppDimens.kt
package com.example.demo.designsystem.theme

import androidx.compose.ui.unit.dp

object AppSpacing {
    val xs = 4.dp
    val s = 8.dp
    val m = 16.dp
    val l = 24.dp
}

object AppRadius {
    val button = 8.dp
    val card = 12.dp
    val sheet = 20.dp
}
```

```kotlin
// File: designsystem/theme/AppTypography.kt
package com.example.demo.designsystem.theme

import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.sp

@Immutable
data class AppTypography(
    val title1: TextStyle,
    val body: TextStyle,
    val caption: TextStyle,
    val button: TextStyle,
)

/**
 * The design's font family. With TTF/OTF files in composeResources/font/ (lowercase snake_case names):
 *
 *   FontFamily(
 *       Font(Res.font.inter_regular, FontWeight.Normal),
 *       Font(Res.font.inter_semibold, FontWeight.SemiBold),
 *   )
 *
 * (imports: org.jetbrains.compose.resources.Font, <package>.generated.resources.Res / .inter_regular …)
 */
@Composable
fun rememberAppFontFamily(): FontFamily = FontFamily.Default

/** One CSS text style: px → sp 1:1, CSS line-height with half-leading (Center, Trim.None). */
fun cssTextStyle(
    fontFamily: FontFamily,
    sizePx: Float,
    weight: FontWeight = FontWeight.Normal,
    lineHeightPx: Float? = null,
    letterSpacingPx: Float = 0f,
): TextStyle = TextStyle(
    fontFamily = fontFamily,
    fontSize = sizePx.sp,
    fontWeight = weight,
    lineHeight = lineHeightPx?.sp ?: TextUnit.Unspecified,
    letterSpacing = letterSpacingPx.sp,
    lineHeightStyle = LineHeightStyle(alignment = LineHeightStyle.Alignment.Center, trim = LineHeightStyle.Trim.None),
)

/** CSS text-transform: uppercase → call `text.uppercase()` where the style is used. */
fun appTypography(fontFamily: FontFamily) = AppTypography(
    title1 = cssTextStyle(fontFamily, 28f, FontWeight.SemiBold, lineHeightPx = 34f, letterSpacingPx = -0.2f),
    body = cssTextStyle(fontFamily, 16f, lineHeightPx = 24f),
    caption = cssTextStyle(fontFamily, 13f, lineHeightPx = 18f),
    button = cssTextStyle(fontFamily, 16f, FontWeight.SemiBold, lineHeightPx = 20f),
)

val LocalAppTypography = staticCompositionLocalOf { appTypography(FontFamily.Default) }
```

```kotlin
// File: designsystem/theme/AppTheme.kt
package com.example.demo.designsystem.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.remember
import com.example.demo.core.storage.ThemeMode

object AppTheme {
    val colors: AppColors
        @Composable @ReadOnlyComposable get() = LocalAppColors.current
    val typography: AppTypography
        @Composable @ReadOnlyComposable get() = LocalAppTypography.current
}

@Composable
fun AppTheme(themeMode: ThemeMode = ThemeMode.SYSTEM, content: @Composable () -> Unit) {
    val dark = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }
    val colors = if (dark) DarkAppColors else LightAppColors
    val fontFamily = rememberAppFontFamily()
    val typography = remember(fontFamily) { appTypography(fontFamily) }
    // Material components (sheets, snackbars, progress) follow the same palette.
    val materialColors = if (dark) {
        darkColorScheme(
            primary = colors.primary, onPrimary = colors.onPrimary, background = colors.background,
            onBackground = colors.textPrimary, surface = colors.surface, onSurface = colors.textPrimary,
            error = colors.error, outline = colors.border,
        )
    } else {
        lightColorScheme(
            primary = colors.primary, onPrimary = colors.onPrimary, background = colors.background,
            onBackground = colors.textPrimary, surface = colors.surface, onSurface = colors.textPrimary,
            error = colors.error, outline = colors.border,
        )
    }
    CompositionLocalProvider(LocalAppColors provides colors, LocalAppTypography provides typography) {
        MaterialTheme(colorScheme = materialColors, content = content)
    }
}
```

```kotlin
// File: designsystem/components/PrimaryButton.kt
package com.example.demo.designsystem.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppTheme

/** Pass the test tag through [modifier]: `Modifier.testTag("login.submit")`. */
@Composable
fun PrimaryButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    isLoading: Boolean = false,
    enabled: Boolean = true,
) {
    val colors = AppTheme.colors
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    Box(
        modifier = modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .alpha(if (enabled) 1f else 0.4f)
            .clip(RoundedCornerShape(AppRadius.button))
            .background(colors.primary.copy(alpha = if (pressed) 0.85f else 1f))
            .clickable(
                interactionSource = interaction,
                indication = null,
                enabled = enabled && !isLoading,
                role = Role.Button,
                onClick = onClick,
            ),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = text,
            style = AppTheme.typography.button,
            color = colors.onPrimary,
            modifier = Modifier.alpha(if (isLoading) 0f else 1f),
        )
        if (isLoading) {
            CircularProgressIndicator(color = colors.onPrimary, strokeWidth = 2.dp, modifier = Modifier.size(20.dp))
        }
    }
}
```

```kotlin
// File: designsystem/components/AppTextField.kt
package com.example.demo.designsystem.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.generated.resources.Res
import com.example.demo.generated.resources.ic_eye
import org.jetbrains.compose.resources.painterResource

/** Tags: [testTag] on the field, "<testTag>.reveal" on the eye toggle, "<testTag>.error" on the message. */
@Composable
fun AppTextField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    testTag: String,
    modifier: Modifier = Modifier,
    error: String? = null,
    isSecure: Boolean = false,
    keyboardType: KeyboardType = KeyboardType.Text,
    imeAction: ImeAction = ImeAction.Next,
) {
    var revealed by rememberSaveable { mutableStateOf(false) }
    val colors = AppTheme.colors
    val typography = AppTheme.typography
    val shape = RoundedCornerShape(AppRadius.button)

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp)
                .clip(shape)
                .background(colors.surface)
                .border(1.dp, if (error == null) colors.border else colors.error, shape)
                .padding(horizontal = AppSpacing.m),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(AppSpacing.s),
        ) {
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                singleLine = true,
                textStyle = typography.body.copy(color = colors.textPrimary),
                cursorBrush = SolidColor(colors.primary),
                visualTransformation = if (isSecure && !revealed) PasswordVisualTransformation() else VisualTransformation.None,
                keyboardOptions = KeyboardOptions(
                    capitalization = KeyboardCapitalization.None,
                    autoCorrectEnabled = false,
                    keyboardType = if (isSecure) KeyboardType.Password else keyboardType,
                    imeAction = imeAction,
                ),
                modifier = Modifier.weight(1f).testTag(testTag),
                decorationBox = { innerTextField ->
                    Box(contentAlignment = Alignment.CenterStart) {
                        if (value.isEmpty()) {
                            Text(placeholder, style = typography.body, color = colors.textSecondary)
                        }
                        innerTextField()
                    }
                },
            )
            if (isSecure) {
                Icon(
                    painter = painterResource(Res.drawable.ic_eye),
                    contentDescription = if (revealed) "Hide password" else "Show password",
                    tint = colors.textSecondary,
                    modifier = Modifier
                        .size(24.dp)
                        .clickable(role = Role.Button) { revealed = !revealed }
                        .testTag("$testTag.reveal"),
                )
            }
        }
        if (error != null) {
            Text(error, style = typography.caption, color = colors.error, modifier = Modifier.testTag("$testTag.error"))
        }
    }
}
```

```kotlin
// File: designsystem/components/ToastHost.kt
package com.example.demo.designsystem.components

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppTheme

/** Toasts/snackbars: `val toast = LocalToast.current; scope.launch { toast.show("Saved") }`. */
class ToastController(val hostState: SnackbarHostState = SnackbarHostState()) {
    suspend fun show(message: String) {
        hostState.currentSnackbarData?.dismiss()
        hostState.showSnackbar(message)
    }
}

/** The default does nothing visible, so screens render in tests and previews without a ToastHost. */
val LocalToast = staticCompositionLocalOf { ToastController() }

@Composable
fun ToastHost(content: @Composable () -> Unit) {
    val controller = remember { ToastController() }
    CompositionLocalProvider(LocalToast provides controller) {
        Box(Modifier.fillMaxSize()) {
            content()
            SnackbarHost(
                hostState = controller.hostState,
                modifier = Modifier.align(Alignment.BottomCenter).safeDrawingPadding().testTag("app.toast"),
            ) { data ->
                Snackbar(
                    snackbarData = data,
                    shape = RoundedCornerShape(AppRadius.button),
                    containerColor = AppTheme.colors.textPrimary,
                    contentColor = AppTheme.colors.surface,
                )
            }
        }
    }
}
```

## Entry points

```kotlin
// File: App.kt
package com.example.demo

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import com.example.demo.app.AppDependencies
import com.example.demo.app.PlatformContext
import com.example.demo.designsystem.components.ToastHost
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.navigation.AppNavHost

/** Shared entry: MainActivity (Android) and MainViewController (iOS) call this. */
@Composable
fun App(context: PlatformContext) {
    val dependencies = remember(context) { AppDependencies(context) }
    val themeMode by dependencies.themePreferences.mode.collectAsState()
    AppTheme(themeMode) {
        ToastHost {
            Box(Modifier.fillMaxSize().background(AppTheme.colors.background)) {
                AppNavHost(dependencies)
            }
        }
    }
}
```

```kotlin
// File: androidMain:MainActivity.kt
package com.example.demo

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId

class MainActivity : ComponentActivity() {
    @OptIn(ExperimentalComposeUiApi::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContent {
            // testTag → resource-id for UI Automator / adb uiautomator dump / Appium.
            Box(Modifier.fillMaxSize().semantics { testTagsAsResourceId = true }) {
                App(context = this@MainActivity)
            }
        }
    }
}
```

```kotlin
// File: iosMain:MainViewController.kt
package com.example.demo

import androidx.compose.ui.window.ComposeUIViewController
import com.example.demo.app.PlatformContext
import platform.UIKit.UIViewController

/** Swift: `MainViewControllerKt.MainViewController()`. */
fun MainViewController(): UIViewController = ComposeUIViewController {
    App(context = PlatformContext.INSTANCE)
}
```

```swift
// File: /iosApp/iosApp/iOSApp.swift
import SwiftUI

@main
struct iOSApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}
```

```swift
// File: /iosApp/iosApp/ContentView.swift
import SwiftUI
import UIKit
import ComposeApp

struct ComposeView: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UIViewController {
        MainViewControllerKt.MainViewController()
    }

    func updateUIViewController(_ uiViewController: UIViewController, context: Context) {}
}

struct ContentView: View {
    var body: some View {
        // Compose draws edge to edge and applies WindowInsets (safe area, keyboard) itself.
        ComposeView()
            .ignoresSafeArea()
    }
}
```

```xml
<!-- File: /iosApp/Info.plist -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CADisableMinimumFrameDurationOnPhone</key>
	<true/>
</dict>
</plist>
```

`Info.plist` is merged with the generated keys (`GENERATE_INFOPLIST_FILE = YES`). It sits outside
the synchronized `iosApp/iosApp/` folder, so it isn't copied as a resource ("Multiple commands produce").

## Resources

```json
// File: /composeApp/src/commonMain/composeResources/files/mockdata/auth_login.json
{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }
```

```json
// File: /composeApp/src/commonMain/composeResources/files/mockdata/auth_login__invalid_credentials.json
{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }
```

```xml
<!-- File: /composeApp/src/commonMain/composeResources/drawable/ic_eye.xml -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#FF000000"
        android:pathData="M12,4.5C7,4.5 2.73,7.61 1,12c1.73,4.39 6,7.5 11,7.5s9.27,-3.11 11,-7.5c-1.73,-4.39 -6,-7.5 -11,-7.5zM12,17c-2.76,0 -5,-2.24 -5,-5s2.24,-5 5,-5 5,2.24 5,5 -2.24,5 -5,5zM12,9c-1.66,0 -3,1.34 -3,3s1.34,3 3,3 3,-1.34 3,-3 -1.34,-3 -3,-3z" />
</vector>
```

```xml
<!-- File: /composeApp/src/commonMain/composeResources/values/strings.xml -->
<resources>
    <string name="app_name">DemoApp</string>
</resources>
```

Mock file names must be unique and valid identifiers (`<area>_<action>[__<scenario>].json`).

## Shared tests

```kotlin
// File: commonTest:core/util/ValidatorsTest.kt
package com.example.demo.core.util

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ValidatorsTest {
    @Test
    fun emptyEmailAsksForEmail() = assertEquals("Please enter your email", Validators.email("  "))

    @Test
    fun malformedEmailIsRejected() = assertEquals("Please enter a valid email", Validators.email("priya@"))

    @Test
    fun validEmailPasses() = assertNull(Validators.email("priya@example.com"))

    @Test
    fun shortPasswordIsRejected() = assertEquals("Password must be at least 8 characters", Validators.password("short"))
}
```

```kotlin
// File: commonTest:core/network/MockApiClientTest.kt
package com.example.demo.core.network

import kotlinx.coroutines.test.runTest
import kotlinx.serialization.Serializable
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.time.Duration

class MockApiClientTest {
    @Serializable
    private data class Greeting(val firstName: String)

    private val files = mapOf(
        "greeting" to """{ "firstName": "Priya" }""",
        "greeting__expired" to """{ "__httpStatus": 401, "message": "Session expired" }""",
        "greeting__server_error" to """{ "__httpStatus": 500, "message": "Try later" }""",
    )

    private fun client(scenarios: Map<String, String> = emptyMap()) =
        MockApiClient(scenarios = scenarios, latency = Duration.ZERO, loadFile = { files[it] })

    private fun endpoint(requiresAuth: Boolean = true) =
        Endpoint(path = "greeting", responseSerializer = Greeting.serializer(), mockFile = "greeting", requiresAuth = requiresAuth)

    @Test
    fun decodesTheDefaultFile() = runTest {
        assertEquals(Greeting("Priya"), client().send(endpoint()))
    }

    @Test
    fun scenario401OnAuthenticatedEndpointIsUnauthorized() = runTest {
        assertFailsWith<ApiException.Unauthorized> { client(mapOf("greeting" to "expired")).send(endpoint()) }
    }

    @Test
    fun scenario401OnPublicEndpointKeepsServerMessage() = runTest {
        val error = assertFailsWith<ApiException.Http> {
            client(mapOf("greeting" to "expired")).send(endpoint(requiresAuth = false))
        }
        assertEquals(ApiException.Http(401, "Session expired"), error)
    }

    @Test
    fun missingFileIsReported() = runTest {
        assertFailsWith<ApiException.MockNotFound> { client(mapOf("greeting" to "nope")).send(endpoint()) }
    }
}
```

```kotlin
// File: commonTest:app/LaunchOptionsTest.kt
package com.example.demo.app

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class LaunchOptionsTest {
    @Test
    fun parsesIosArguments() {
        val options = LaunchOptions.fromArguments(
            listOf("/path/App", "-use-mock-api", "-ui-testing", "-start-route", "home",
                "-mock-scenario", "auth_login=invalid_credentials", "-mock-scenario", "accounts=empty"),
        )
        assertTrue(options.useMockApi)
        assertTrue(options.isUiTesting)
        assertEquals("home", options.startRoute)
        assertEquals(mapOf("auth_login" to "invalid_credentials", "accounts" to "empty"), options.mockScenarios)
    }

    @Test
    fun parsesCommaSeparatedScenarios() {
        assertEquals(mapOf("a" to "b", "c" to "d"), LaunchOptions.parseScenarios(listOf("a=b, c=d", "broken")))
    }
}
```

Real mock files are read through `Res` only at runtime, so this contract test runs on a device
(assets are packaged in the APK):

```kotlin
// File: androidInstrumentedTest:core/network/MockDataContractTest.kt
package com.example.demo.core.network

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull

class MockDataContractTest {
    @Test
    fun loginMockAndErrorScenarioArePackaged() {
        runBlocking {
            val login = assertNotNull(readMockFile("auth_login"))
            val user = (ApiJson.parseToJsonElement(login) as JsonObject).getValue("user").jsonObject
            assertEquals("Priya", user.getValue("firstName").jsonPrimitive.content)
            assertNotNull(readMockFile("auth_login__invalid_credentials"))
        }
    }
}
```

```swift
// File: /iosApp/iosAppUITests/SmokeUITests.swift
import XCTest

/// XCUITest smoke tests. Compose UI tests (iosTest) are the main UI-test layer.
/// Compose elements are found by testTag (→ accessibilityIdentifier) with `.any` queries.
final class SmokeUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    private func launch(_ extra: [String] = []) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-testing", "-use-mock-api"] + extra
        app.launch()
        return app
    }

    func testLoginScreenAppears() {
        let app = launch()
        XCTAssertTrue(app.descendants(matching: .any)["login.email"].waitForExistence(timeout: 15))
        XCTAssertTrue(app.descendants(matching: .any)["login.submit"].exists)
    }

    func testStartRouteOpensHome() {
        let app = launch(["-start-route", "home"])
        let greeting = app.descendants(matching: .any)["home.greeting"]
        XCTAssertTrue(greeting.waitForExistence(timeout: 15))
        XCTAssertEqual(greeting.label, "Hi, Priya")
    }
}
```
