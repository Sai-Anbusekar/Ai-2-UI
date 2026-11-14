# Shared foundation (Android, all architectures)

> Templates written without a build; verified on first project build (v2.0.0).

The Kotlin equivalent of `../ios-swiftui/shared-foundation.md`. These files are the same for MVVM,
MVI and Clean MVVM. Read `PLATFORM.md` first (toolchain, versions, commands). Replace every sample
value with the measured value from `Design_System.md`.

Conventions:
- Package `com.example.demo` stands for the real package. `// File:` paths are relative to
  `app/src/main/java/com/example/demo/` unless they start with `app/src/...`.
- Kotlin 2.2, Compose BOM, `StateFlow`, coroutines, kotlinx.serialization, OkHttp. Manual DI.
- Test tags: `<screen>.<element>` (`login.email`, `login.submit`, `home.greeting`), set with
  `Modifier.testTag(...)`. `AppRoot` sets `testTagsAsResourceId = true` so UI Automator and
  screenshot tooling see them as resource ids.
- Launch options (debug builds), as Intent extras: `use_mock_api` (bool), `api_base_url` (string),
  `mock_scenario` (`<mockFile>=<scenario>[,<mockFile>=<scenario>]`), `ui_testing` (bool),
  `start_route` (string).
- In Clean MVVM, `core/network` stays infrastructure used by the `data` layer, as on iOS.

## Networking

```kotlin
// File: core/network/Endpoint.kt
package com.example.demo.core.network

import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.serializer

enum class HttpMethod { GET, POST, PUT, PATCH, DELETE }

/**
 * One API call. `mockFile` names the JSON file in app/src/main/assets/mockdata/ that MockApiClient
 * serves. Use `Unit` as the response type for 204 / ignored bodies.
 */
data class Endpoint<T>(
    val path: String,
    val method: HttpMethod = HttpMethod.GET,
    val query: Map<String, String> = emptyMap(),
    val headers: Map<String, String> = emptyMap(),
    val body: JsonElement? = null,
    val requiresAuth: Boolean = true,
    val mockFile: String,
    val responseSerializer: KSerializer<T>,
    /** false for endpoints whose JSON is not wrapped in the API's envelope (see ResponseEnvelope). */
    val unwrapEnvelope: Boolean = true,
) {
    companion object {
        inline fun <reified T> get(
            path: String,
            mockFile: String,
            query: Map<String, String> = emptyMap(),
            requiresAuth: Boolean = true,
        ): Endpoint<T> = Endpoint(
            path = path, method = HttpMethod.GET, query = query, requiresAuth = requiresAuth,
            mockFile = mockFile, responseSerializer = serializer<T>(),
        )

        inline fun <reified B, reified T> send(
            method: HttpMethod,
            path: String,
            body: B,
            mockFile: String,
            requiresAuth: Boolean = true,
        ): Endpoint<T> = Endpoint(
            path = path, method = method, body = ApiJson.encodeToJsonElement(body),
            requiresAuth = requiresAuth, mockFile = mockFile, responseSerializer = serializer<T>(),
        )
    }
}
```

```kotlin
// File: core/network/ApiJson.kt
package com.example.demo.core.network

import kotlinx.serialization.json.Json

/** One Json configuration for requests, responses and mock files. */
val ApiJson: Json = Json {
    ignoreUnknownKeys = true     // mocks/servers may add fields (and "__httpStatus")
    explicitNulls = false        // missing optional fields decode as null
    encodeDefaults = true
    coerceInputValues = true     // null for a non-null field with a default uses the default
}
```

```kotlin
// File: core/network/ApiError.kt
package com.example.demo.core.network

/** Every failure of an ApiClient is one of these. Use the design's own copy where the HTML shows one. */
sealed class ApiError(message: String) : Exception(message) {
    abstract val userMessage: String

    data object InvalidUrl : ApiError("Invalid URL") {
        override val userMessage = "Invalid request."
    }

    data object Unauthorized : ApiError("Unauthorized") {
        override val userMessage = "Your session has expired. Please sign in again."
    }

    data class Http(val status: Int, val serverMessage: String?) : ApiError("HTTP $status") {
        override val userMessage get() = serverMessage ?: "Something went wrong. Please try again."
    }

    data class Decoding(val detail: String) : ApiError("Decoding: $detail") {
        override val userMessage = "We received an unexpected response."
    }

    data class Transport(val detail: String) : ApiError("Transport: $detail") {
        override val userMessage = "Check your internet connection and try again."
    }

    data class MockNotFound(val name: String) : ApiError("Mock $name.json not found") {
        override val userMessage = "Mock data $name.json not found."
    }
}
```

```kotlin
// File: core/network/ResponseDecoding.kt
package com.example.demo.core.network

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * The API's response envelope, from the API report / proposed spec.
 * - `ResponseEnvelope()` (default): the body IS the payload.
 * - `ResponseEnvelope(dataKey = "data", successKey = "success")` for
 *   `{ "success": true, "data": { ... }, "message": "..." }`: the payload is `data`, and a 2xx
 *   body with `"success": false` becomes ApiError.Http(status, message).
 */
data class ResponseEnvelope(val dataKey: String? = null, val successKey: String? = null)

internal object ResponseDecoding {
    private const val UNIT_SERIAL_NAME = "kotlin.Unit"

    fun <T> decode(json: Json, endpoint: Endpoint<T>, text: String, envelope: ResponseEnvelope, status: Int): T {
        if (endpoint.responseSerializer.descriptor.serialName == UNIT_SERIAL_NAME) {
            @Suppress("UNCHECKED_CAST")
            return Unit as T
        }
        if (text.isBlank()) throw ApiError.Decoding("Empty body")
        val element = parse(json, text)
        return decode(json, endpoint, element, envelope, status)
    }

    fun <T> decode(json: Json, endpoint: Endpoint<T>, element: JsonElement, envelope: ResponseEnvelope, status: Int): T {
        if (endpoint.responseSerializer.descriptor.serialName == UNIT_SERIAL_NAME) {
            @Suppress("UNCHECKED_CAST")
            return Unit as T
        }
        var payload = element
        if (endpoint.unwrapEnvelope && element is JsonObject) {
            val successKey = envelope.successKey
            if (successKey != null && (element[successKey] as? JsonPrimitive)?.booleanOrNull == false) {
                throw ApiError.Http(status, errorMessage(element))
            }
            val dataKey = envelope.dataKey
            if (dataKey != null && element.containsKey(dataKey)) {
                payload = element.getValue(dataKey)
            }
        }
        return try {
            json.decodeFromJsonElement(endpoint.responseSerializer, payload)
        } catch (e: SerializationException) {
            throw ApiError.Decoding(e.message ?: e.toString())
        } catch (e: IllegalArgumentException) {
            throw ApiError.Decoding(e.message ?: e.toString())
        }
    }

    fun parse(json: Json, text: String): JsonElement = try {
        json.parseToJsonElement(text)
    } catch (e: SerializationException) {
        throw ApiError.Decoding(e.message ?: e.toString())
    }

    /** `message`, `error.message` or a string `error` (matches the error model in the API report). */
    fun errorMessage(element: JsonElement?): String? {
        val obj = element as? JsonObject ?: return null
        (obj["message"] as? JsonPrimitive)?.takeIf { it.isString }?.let { return it.content }
        val error = obj["error"]
        if (error is JsonPrimitive && error.isString) return error.content
        return ((error as? JsonObject)?.get("message") as? JsonPrimitive)?.takeIf { it.isString }?.content
    }

    fun errorMessage(json: Json, text: String): String? =
        if (text.isBlank()) null else runCatching { errorMessage(json.parseToJsonElement(text)) }.getOrNull()
}
```

```kotlin
// File: core/network/ApiClient.kt
package com.example.demo.core.network

interface ApiClient {
    /** Throws only ApiError. Main-safe: implementations switch to their own dispatcher. */
    suspend fun <T> send(endpoint: Endpoint<T>): T
}
```

```kotlin
// File: core/network/HttpApiClient.kt
package com.example.demo.core.network

import com.example.demo.core.storage.TokenStore
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException

class HttpApiClient(
    baseUrl: String,
    private val tokenStore: TokenStore,
    private val okHttp: OkHttpClient = OkHttpClient(),
    private val envelope: ResponseEnvelope = ResponseEnvelope(),
    private val json: Json = ApiJson,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
) : ApiClient {

    private val baseUrl: HttpUrl = baseUrl.toHttpUrl()   // IllegalArgumentException on a bad URL: fail at startup

    override suspend fun <T> send(endpoint: Endpoint<T>): T = withContext(ioDispatcher) {
        val request = buildRequest(endpoint)
        val (status, text) = try {
            okHttp.newCall(request).execute().use { response -> response.code to response.body?.string().orEmpty() }
        } catch (e: IOException) {
            throw ApiError.Transport(e.message ?: e.javaClass.simpleName)
        }
        when {
            status in 200..299 -> Unit
            // Expired session. A failed login (public endpoint) falls through to Http with the server message.
            status == 401 && endpoint.requiresAuth -> throw ApiError.Unauthorized
            else -> throw ApiError.Http(status, ResponseDecoding.errorMessage(json, text))
        }
        ResponseDecoding.decode(json, endpoint, text, envelope, status)
    }

    private fun buildRequest(endpoint: Endpoint<*>): Request {
        val url = try {
            baseUrl.newBuilder()
                .addPathSegments(endpoint.path.trimStart('/'))
                .apply { endpoint.query.forEach { (name, value) -> addQueryParameter(name, value) } }
                .build()
        } catch (e: IllegalArgumentException) {
            throw ApiError.InvalidUrl
        }
        val body: RequestBody? = when {
            endpoint.body != null -> endpoint.body.toString().toRequestBody(JSON_MEDIA_TYPE)
            endpoint.method in BODY_METHODS -> ByteArray(0).toRequestBody(null)
            else -> null
        }
        return Request.Builder()
            .url(url)
            .method(endpoint.method.name, body)
            .header("Accept", "application/json")
            .apply {
                endpoint.headers.forEach { (name, value) -> header(name, value) }
                if (endpoint.requiresAuth) tokenStore.accessToken?.let { header("Authorization", "Bearer $it") }
            }
            .build()
    }

    private companion object {
        val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
        val BODY_METHODS = setOf(HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH)
    }
}
```

```kotlin
// File: core/network/MockApiClient.kt
package com.example.demo.core.network

import android.content.res.AssetManager
import kotlinx.coroutines.delay
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import java.io.File
import java.io.IOException

/** Where mock JSON comes from: APK assets in the app, the source folder in JVM unit tests. */
fun interface MockDataSource {
    /** Returns the file's text, or null when `<name>.json` does not exist. */
    fun read(name: String): String?
}

class AssetMockDataSource(private val assets: AssetManager, private val folder: String = "mockdata") : MockDataSource {
    override fun read(name: String): String? = try {
        assets.open("$folder/$name.json").bufferedReader().use { it.readText() }
    } catch (e: IOException) {
        null
    }
}

/** JVM unit tests: FileMockDataSource(File("src/main/assets/mockdata")) (Gradle runs tests in the module dir). */
class FileMockDataSource(private val directory: File) : MockDataSource {
    override fun read(name: String): String? = File(directory, "$name.json").takeIf { it.isFile }?.readText()
}

/**
 * Serves assets/mockdata/<mockFile>.json after a small delay so loading states are visible.
 * Scenario `<mockFile>=<scenario>` (extra `mock_scenario`) loads <mockFile>__<scenario>.json instead.
 * A mock file containing "__httpStatus": 401 (or any non-2xx) simulates that error.
 */
class MockApiClient(
    private val source: MockDataSource,
    private val latencyMs: Long = 400,
    private val scenarios: Map<String, String> = emptyMap(),
    private val envelope: ResponseEnvelope = ResponseEnvelope(),
    private val json: Json = ApiJson,
) : ApiClient {

    override suspend fun <T> send(endpoint: Endpoint<T>): T {
        if (latencyMs > 0) delay(latencyMs)
        val name = scenarios[endpoint.mockFile]?.let { "${endpoint.mockFile}__$it" } ?: endpoint.mockFile
        val text = source.read(name) ?: throw ApiError.MockNotFound(name)
        val element = ResponseDecoding.parse(json, text)
        val status = ((element as? JsonObject)?.get("__httpStatus") as? JsonPrimitive)?.intOrNull ?: 200
        if (status !in 200..299) {
            if (status == 401 && endpoint.requiresAuth) throw ApiError.Unauthorized
            throw ApiError.Http(status, ResponseDecoding.errorMessage(element))
        }
        return ResponseDecoding.decode(json, endpoint, element, envelope, status)
    }
}
```

```kotlin
// File: core/network/AppEnvironment.kt
package com.example.demo.core.network

import android.content.Context
import com.example.demo.BuildConfig
import com.example.demo.app.LaunchOptions
import com.example.demo.core.storage.TokenStore

sealed interface AppEnvironment {
    data object Mock : AppEnvironment
    data class Live(val baseUrl: String) : AppEnvironment

    companion object {
        /** Phase 3 sets USE_MOCK_API / API_BASE_URL in app/build.gradle.kts (mock without API docs). */
        val default: AppEnvironment
            get() = if (BuildConfig.USE_MOCK_API) Mock else Live(BuildConfig.API_BASE_URL)

        /** Launch extras win (`use_mock_api`, `api_base_url`); otherwise the build default. */
        fun resolve(options: LaunchOptions): AppEnvironment = when {
            options.useMockApi -> Mock
            options.apiBaseUrl != null -> Live(options.apiBaseUrl)
            else -> default
        }
    }
}

/** Phase 3: set the envelope from the API report, e.g. ResponseEnvelope(dataKey = "data"). */
val ApiEnvelope = ResponseEnvelope()

fun AppEnvironment.makeClient(context: Context, tokenStore: TokenStore, scenarios: Map<String, String>): ApiClient =
    when (this) {
        AppEnvironment.Mock -> MockApiClient(AssetMockDataSource(context.assets), scenarios = scenarios, envelope = ApiEnvelope)
        is AppEnvironment.Live -> HttpApiClient(baseUrl, tokenStore, envelope = ApiEnvelope)
    }
```

## Storage

```kotlin
// File: core/storage/TokenStore.kt
package com.example.demo.core.storage

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

interface TokenStore {
    var accessToken: String?
}

/** Tests and UI tests (`ui_testing`). */
class InMemoryTokenStore(override var accessToken: String? = null) : TokenStore

/**
 * Production: the token is AES-256-GCM encrypted with a non-exportable Android Keystore key and
 * the ciphertext is kept in private SharedPreferences. Never store tokens in plain prefs/DataStore.
 * (EncryptedSharedPreferences is deprecated; Tink is the alternative when you need more than a token.)
 * Synchronous; HttpApiClient reads it on Dispatchers.IO.
 */
class KeystoreTokenStore(context: Context, private val keyAlias: String = "access_token_key") : TokenStore {
    private val prefs = context.applicationContext.getSharedPreferences("secure_tokens", Context.MODE_PRIVATE)

    override var accessToken: String?
        get() = prefs.getString(KEY_TOKEN, null)?.let(::decrypt)
        set(value) {
            prefs.edit {
                if (value == null) remove(KEY_TOKEN) else putString(KEY_TOKEN, encrypt(value))
            }
        }

    private fun secretKey(): SecretKey {
        val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        (keyStore.getEntry(keyAlias, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(keyAlias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return generator.generateKey()
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, secretKey())
        val bytes = cipher.iv + cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(bytes, Base64.NO_WRAP)
    }

    /** null when the data is corrupt or the key is gone (e.g. restored to another device). */
    private fun decrypt(stored: String): String? = runCatching {
        val bytes = Base64.decode(stored, Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, secretKey(), GCMParameterSpec(128, bytes, 0, IV_SIZE))
        String(cipher.doFinal(bytes, IV_SIZE, bytes.size - IV_SIZE), Charsets.UTF_8)
    }.getOrNull()

    private companion object {
        const val ANDROID_KEYSTORE = "AndroidKeyStore"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val IV_SIZE = 12
        const val KEY_TOKEN = "access_token"
    }
}
```

```kotlin
// File: core/storage/ThemePreferences.kt
package com.example.demo.core.storage

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.example.demo.designsystem.theme.ThemeMode
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map

/** One DataStore per file per process: keep this delegate top-level and use it only here. */
val Context.settingsDataStore: DataStore<Preferences> by preferencesDataStore(name = "settings")

/** The in-app light/dark override (System follows the device). */
interface ThemePreferences {
    val themeMode: Flow<ThemeMode>
    suspend fun setThemeMode(mode: ThemeMode)
}

class DataStoreThemePreferences(private val dataStore: DataStore<Preferences>) : ThemePreferences {
    override val themeMode: Flow<ThemeMode> = dataStore.data.map { prefs ->
        prefs[KEY]?.let { stored -> ThemeMode.entries.firstOrNull { it.name == stored } } ?: ThemeMode.System
    }

    override suspend fun setThemeMode(mode: ThemeMode) {
        dataStore.edit { it[KEY] = mode.name }
    }

    private companion object {
        val KEY = stringPreferencesKey("theme_mode")
    }
}

/** UI tests: no state leaks between runs. */
class InMemoryThemePreferences(initial: ThemeMode = ThemeMode.System) : ThemePreferences {
    private val state = MutableStateFlow(initial)
    override val themeMode: Flow<ThemeMode> = state.asStateFlow()
    override suspend fun setThemeMode(mode: ThemeMode) {
        state.value = mode
    }
}
```

## Launch options and validation

`app/LaunchOptions.kt` is written by `create_project.py` (same content as below; keep it).

```kotlin
// File: app/LaunchOptions.kt
package com.example.demo.app

import android.content.Intent
import com.example.demo.BuildConfig

/** Debug launch options (Intent extras). Ignored in release builds. */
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
```

```kotlin
// File: core/util/Validators.kt
package com.example.demo.core.util

/** Messages are copied verbatim from the HTML validation states (Screen_Specifications.md). */
object Validators {
    private val EMAIL = Regex("^[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}$", RegexOption.IGNORE_CASE)

    fun email(value: String): String? {
        val trimmed = value.trim()
        if (trimmed.isEmpty()) return "Please enter your email"
        return if (EMAIL.matches(trimmed)) null else "Please enter a valid email"
    }

    /** Counts code points (closer to Swift's Character count than String.length for emoji). */
    fun password(value: String): String? =
        if (value.codePointCount(0, value.length) < 8) "Password must be at least 8 characters" else null
}
```

## Design system

```kotlin
// File: designsystem/theme/AppColors.kt
package com.example.demo.designsystem.theme

import androidx.compose.material3.ColorScheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/**
 * Values from Documentation/Design_System.md (measured in the browser). Never approximate.
 * Color(0xAARRGGBB): CSS #RRGGBB -> 0xFFRRGGBB; CSS #RRGGBBAA -> 0xAARRGGBB (alpha moves to the front).
 * Dark values: only from the design's dark mode. If the HTML has none, DarkAppColors = LightAppColors
 * and the override UI is hidden (record it in the gap analysis).
 */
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
)

val LightAppColors = AppColors(
    primary = Color(0xFF1A73E8),        // #1A73E8
    onPrimary = Color(0xFFFFFFFF),
    background = Color(0xFFF7F8FA),     // #F7F8FA
    surface = Color(0xFFFFFFFF),
    textPrimary = Color(0xFF1F2937),
    textSecondary = Color(0xFF6B7280),
    border = Color(0xFFE5E7EB),
    error = Color(0xFFD93025),
)

val DarkAppColors = AppColors(
    primary = Color(0xFF8AB4F8),
    onPrimary = Color(0xFF0B1B33),
    background = Color(0xFF0F1115),
    surface = Color(0xFF1A1D23),
    textPrimary = Color(0xFFF3F4F6),
    textSecondary = Color(0xFF9CA3AF),
    border = Color(0xFF2D3139),
    error = Color(0xFFF28B82),
)

val LocalAppColors = staticCompositionLocalOf { LightAppColors }

/** So Material3 components (ModalBottomSheet, Snackbar, ripple) use the measured tokens too. */
fun AppColors.toMaterialColorScheme(dark: Boolean): ColorScheme =
    if (dark) {
        darkColorScheme(
            primary = primary, onPrimary = onPrimary, background = background, onBackground = textPrimary,
            surface = surface, onSurface = textPrimary, onSurfaceVariant = textSecondary,
            outline = border, error = error,
        )
    } else {
        lightColorScheme(
            primary = primary, onPrimary = onPrimary, background = background, onBackground = textPrimary,
            surface = surface, onSurface = textPrimary, onSurfaceVariant = textSecondary,
            outline = border, error = error,
        )
    }
```

```kotlin
// File: designsystem/theme/AppGradients.kt
package com.example.demo.designsystem.theme

import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.LinearGradientShader
import androidx.compose.ui.graphics.Shader
import androidx.compose.ui.graphics.ShaderBrush
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

/**
 * CSS `linear-gradient(<angle>deg, ...)`, exact for any box size: 0deg points up, 90deg right, and the
 * gradient line is stretched so the 0%/100% stops touch the corners, as in CSS.
 */
fun cssLinearGradient(angleDeg: Float, vararg stops: Pair<Float, Color>): Brush = object : ShaderBrush() {
    override fun createShader(size: Size): Shader {
        val radians = Math.toRadians(angleDeg.toDouble())
        val sx = sin(radians).toFloat()
        val cy = cos(radians).toFloat()
        val half = (abs(size.width * sx) + abs(size.height * cy)) / 2f
        val center = Offset(size.width / 2f, size.height / 2f)
        return LinearGradientShader(
            from = Offset(center.x - sx * half, center.y + cy * half),
            to = Offset(center.x + sx * half, center.y - cy * half),
            colors = stops.map { it.second },
            colorStops = stops.map { it.first },
        )
    }
}

object AppGradients {
    /** CSS: linear-gradient(135deg, #1A73E8 0%, #6C5CE7 100%) */
    val balanceCard: Brush = cssLinearGradient(135f, 0f to Color(0xFF1A73E8), 1f to Color(0xFF6C5CE7))
}
```

```kotlin
// File: designsystem/theme/AppDimens.kt
package com.example.demo.designsystem.theme

import androidx.compose.ui.unit.dp

/** CSS px = dp when the HTML viewport width equals the device width in dp (see PLATFORM.md). */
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

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.sp

/**
 * Fonts live in app/src/main/res/font/ with lowercase names (Inter-SemiBold.ttf -> inter_semibold.ttf).
 * Replace FontFamily.Default with, e.g.:
 *   FontFamily(
 *       Font(R.font.inter_regular, FontWeight.Normal),
 *       Font(R.font.inter_semibold, FontWeight.SemiBold),
 *   )
 * (import androidx.compose.ui.text.font.Font and com.example.demo.R). Declare one Font per weight
 * the design uses; a missing weight is synthesised (faux bold) instead of failing.
 */
val AppFontFamily: FontFamily = FontFamily.Default

/** CSS line-height spreads extra space evenly above and below each line: Center + no trim. */
private val CssLineHeight = LineHeightStyle(
    alignment = LineHeightStyle.Alignment.Center,
    trim = LineHeightStyle.Trim.None,
)

/** CSS px -> sp 1:1 (font-size, line-height, letter-spacing in px). letter-spacing in em -> .em. */
private fun style(size: Float, weight: FontWeight, lineHeight: Float, letterSpacing: Float = 0f) = TextStyle(
    fontFamily = AppFontFamily,
    fontWeight = weight,
    fontSize = size.sp,
    lineHeight = lineHeight.sp,
    letterSpacing = letterSpacing.sp,
    lineHeightStyle = CssLineHeight,
)

object AppTextStyles {
    val title1 = style(28f, FontWeight.SemiBold, lineHeight = 34f, letterSpacing = -0.2f)
    val body = style(16f, FontWeight.Normal, lineHeight = 24f)
    val caption = style(13f, FontWeight.Normal, lineHeight = 18f)
    val button = style(16f, FontWeight.SemiBold, lineHeight = 20f)
    // text-transform: uppercase -> uppercase the string at the call site (text.uppercase()).
}

/** Material components (Snackbar, sheets) read these; feature code uses AppTextStyles directly. */
val AppMaterialTypography = Typography(
    titleLarge = AppTextStyles.title1,
    bodyLarge = AppTextStyles.body,
    bodyMedium = AppTextStyles.body,
    bodySmall = AppTextStyles.caption,
    labelLarge = AppTextStyles.button,
)
```

```kotlin
// File: designsystem/theme/AppTheme.kt
package com.example.demo.designsystem.theme

import android.app.Activity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat

enum class ThemeMode { System, Light, Dark }

@Composable
fun AppTheme(mode: ThemeMode = ThemeMode.System, content: @Composable () -> Unit) {
    val dark = when (mode) {
        ThemeMode.System -> isSystemInDarkTheme()
        ThemeMode.Light -> false
        ThemeMode.Dark -> true
    }
    val colors = if (dark) DarkAppColors else LightAppColors

    // enableEdgeToEdge() picks status-bar icon colours from the *system* theme; the in-app override must fix them.
    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = (view.context as? Activity)?.window ?: return@SideEffect
            WindowCompat.getInsetsController(window, view).apply {
                isAppearanceLightStatusBars = !dark
                isAppearanceLightNavigationBars = !dark
            }
        }
    }

    CompositionLocalProvider(LocalAppColors provides colors) {
        MaterialTheme(
            colorScheme = colors.toMaterialColorScheme(dark),
            typography = AppMaterialTypography,
            content = content,
        )
    }
}

/** `AppTheme.colors.primary` inside composables. */
object AppTheme {
    val colors: AppColors
        @Composable @ReadOnlyComposable
        get() = LocalAppColors.current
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
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

/**
 * Filled button with loading and disabled states. Pass the test tag through `modifier`
 * (`Modifier.testTag("login.submit")`). While loading it is not clickable (assertIsNotEnabled()).
 */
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
    val shape = RoundedCornerShape(AppRadius.button)
    Box(
        modifier = modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .alpha(if (enabled) 1f else 0.4f)
            .clip(shape)
            .background(colors.primary.copy(alpha = if (pressed) 0.85f else 1f), shape)
            .clickable(
                interactionSource = interaction,
                indication = null,               // the HTML has no ripple; pressed alpha instead
                enabled = enabled && !isLoading,
                role = Role.Button,
                onClick = onClick,
            )
            .semantics { if (isLoading) stateDescription = "Loading" },
        contentAlignment = Alignment.Center,
    ) {
        if (isLoading) {
            CircularProgressIndicator(color = colors.onPrimary, strokeWidth = 2.dp, modifier = Modifier.size(20.dp))
        } else {
            Text(text = text, style = AppTextStyles.button, color = colors.onPrimary)
        }
    }
}

@Preview
@Composable
private fun PrimaryButtonPreview() {
    AppTheme {
        androidx.compose.foundation.layout.Column {
            PrimaryButton("Log in", onClick = {})
            PrimaryButton("Log in", onClick = {}, isLoading = true)
            PrimaryButton("Log in", onClick = {}, enabled = false)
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
import androidx.compose.foundation.text.KeyboardActions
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.example.demo.R
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

/**
 * BasicTextField (not OutlinedTextField) so height, padding and border match the HTML exactly.
 * Tags: `<testTag>` on the editable field, `<testTag>.reveal` on the eye toggle, `<testTag>.error`.
 * R.drawable.ic_eye comes from svg_to_vector.py (ic_eye.svg from HTML_Analysis/Assets/svg).
 */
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
    keyboardActions: KeyboardActions = KeyboardActions.Default,
) {
    val colors = AppTheme.colors
    var revealed by rememberSaveable { mutableStateOf(false) }
    val shape = RoundedCornerShape(AppRadius.button)

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp)
                .background(colors.surface, shape)
                .border(1.dp, if (error == null) colors.border else colors.error, shape)
                .padding(horizontal = AppSpacing.m),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(AppSpacing.s),
        ) {
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                modifier = Modifier.weight(1f).testTag(testTag),
                singleLine = true,
                textStyle = AppTextStyles.body.copy(color = colors.textPrimary),
                cursorBrush = SolidColor(colors.primary),
                visualTransformation = if (isSecure && !revealed) PasswordVisualTransformation() else VisualTransformation.None,
                keyboardOptions = KeyboardOptions(
                    capitalization = KeyboardCapitalization.None,
                    autoCorrectEnabled = false,
                    keyboardType = if (isSecure) KeyboardType.Password else keyboardType,
                    imeAction = imeAction,
                ),
                keyboardActions = keyboardActions,
                decorationBox = { innerTextField ->
                    Box(contentAlignment = Alignment.CenterStart) {
                        if (value.isEmpty()) {
                            Text(placeholder, style = AppTextStyles.body, color = colors.textSecondary)
                        }
                        innerTextField()
                    }
                },
            )
            if (isSecure) {
                Icon(
                    painter = painterResource(R.drawable.ic_eye),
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
            Text(
                text = error,
                style = AppTextStyles.caption,
                color = colors.error,
                modifier = Modifier.testTag("$testTag.error"),
            )
        }
    }
}
```

```kotlin
// File: designsystem/components/AppSnackbarHost.kt
package com.example.demo.designsystem.components

import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

/**
 * The app's toast. Show one from any screen:
 *   val snackbar = LocalSnackbarHostState.current
 *   val scope = rememberCoroutineScope()
 *   scope.launch { snackbar.showSnackbar("Transfer sent") }
 * Style it like the HTML toast (position, colours, radius); tag "app.toast".
 */
val LocalSnackbarHostState = staticCompositionLocalOf<SnackbarHostState> {
    error("LocalSnackbarHostState not provided; AppRoot provides it")
}

@Composable
fun AppSnackbarHost(state: SnackbarHostState, modifier: Modifier = Modifier) {
    SnackbarHost(hostState = state, modifier = modifier) { data ->
        Snackbar(
            modifier = Modifier.padding(AppSpacing.m).testTag("app.toast"),
            shape = RoundedCornerShape(AppRadius.card),
            containerColor = AppTheme.colors.textPrimary,
            contentColor = AppTheme.colors.surface,
        ) {
            Text(data.visuals.message, style = AppTextStyles.body)
        }
    }
}
```

## App entry (shared shape)

Every architecture uses the same `MainApplication` / `MainActivity` / `AppRoot` shape. Only the
container type (`AppContainer`) and the `AppNavHost` contents differ; see the architecture file.

```kotlin
// File: MainApplication.kt
package com.example.demo

import android.app.Application
import com.example.demo.app.AppContainer      // clean-mvvm: com.example.demo.di.AppContainer
import com.example.demo.app.LaunchOptions

/**
 * Holds the composition root. Rebuilt only when the launch options change (instrumented tests launch
 * MainActivity several times in one process with different extras, e.g. mock scenarios).
 */
class MainApplication : Application() {
    private var cached: AppContainer? = null

    fun container(options: LaunchOptions): AppContainer =
        cached?.takeIf { it.launchOptions == options } ?: AppContainer(this, options).also { cached = it }
}
```

```kotlin
// File: MainActivity.kt
package com.example.demo

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.example.demo.app.AppRoot
import com.example.demo.app.LaunchOptions

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        val options = LaunchOptions.from(intent)
        val container = (application as MainApplication).container(options)
        setContent { AppRoot(container) }
    }
}
```

```kotlin
// File: app/AppRoot.kt
package com.example.demo.app

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.demo.designsystem.components.AppSnackbarHost
import com.example.demo.designsystem.components.LocalSnackbarHostState
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.designsystem.theme.ThemeMode
import com.example.demo.navigation.AppNavHost

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun AppRoot(container: AppContainer) {
    val themeMode by container.themePreferences.themeMode.collectAsStateWithLifecycle(initialValue = ThemeMode.System)
    AppTheme(mode = themeMode) {
        val snackbarHostState = remember { SnackbarHostState() }
        CompositionLocalProvider(LocalSnackbarHostState provides snackbarHostState) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .semantics { testTagsAsResourceId = true },   // test tags visible to UI Automator / adb
            ) {
                AppNavHost(container)
                AppSnackbarHost(
                    state = snackbarHostState,
                    modifier = Modifier.align(Alignment.BottomCenter).navigationBarsPadding(),
                )
            }
        }
    }
}
```

## Mock data

`app/src/main/assets/mockdata/auth_login.json` (the file name is the endpoint's `mockFile`):

```json
{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }
```

`app/src/main/assets/mockdata/auth_login__invalid_credentials.json`:

```json
{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }
```

Copy the files from `HTML_Analysis/MockData/` unchanged; the same JSON serves iOS and Android. If
the API uses an envelope, the mocks contain the envelope too and `ApiEnvelope` unwraps both.

## Foundation tests (JVM, `app/src/test/java/com/example/demo/`)

```kotlin
// File: app/src/test/java/com/example/demo/core/network/HttpApiClientTest.kt
package com.example.demo.core.network

import com.example.demo.core.storage.InMemoryTokenStore
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.Serializable
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Test

class HttpApiClientTest {
    @Serializable
    data class Me(val id: String)

    private val server = MockWebServer()

    @After
    fun tearDown() = server.shutdown()

    private fun client(envelope: ResponseEnvelope = ResponseEnvelope()) =
        HttpApiClient(server.url("/v1/").toString(), InMemoryTokenStore("t0k"), envelope = envelope)

    @Test
    fun publicEndpoint401IsHttpErrorWithServerMessage() = runTest {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"message":"Email or password is incorrect"}"""))
        val endpoint = Endpoint.get<Me>("auth/check", mockFile = "auth_check", requiresAuth = false)

        val error = runCatching { client().send(endpoint) }.exceptionOrNull()

        assertEquals(ApiError.Http(401, "Email or password is incorrect"), error)
        assertEquals(null, server.takeRequest().getHeader("Authorization"))
    }

    @Test
    fun authEndpoint401IsUnauthorizedAndSendsBearerToken() = runTest {
        server.enqueue(MockResponse().setResponseCode(401))
        val error = runCatching { client().send(Endpoint.get<Me>("me", mockFile = "me")) }.exceptionOrNull()

        assertEquals(ApiError.Unauthorized, error)
        val request = server.takeRequest()
        assertEquals("/v1/me", request.path)
        assertEquals("Bearer t0k", request.getHeader("Authorization"))
    }

    @Test
    fun envelopeIsUnwrappedAndSuccessFalseIsAnError() = runTest {
        server.enqueue(MockResponse().setBody("""{"success":true,"data":{"id":"u_1"}}"""))
        server.enqueue(MockResponse().setBody("""{"success":false,"message":"Account locked"}"""))
        val sut = client(ResponseEnvelope(dataKey = "data", successKey = "success"))

        assertEquals(Me("u_1"), sut.send(Endpoint.get<Me>("me", mockFile = "me")))
        assertEquals(ApiError.Http(200, "Account locked"),
            runCatching { sut.send(Endpoint.get<Me>("me", mockFile = "me")) }.exceptionOrNull())
    }
}
```

```kotlin
// File: app/src/test/java/com/example/demo/core/util/ValidatorsTest.kt
package com.example.demo.core.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ValidatorsTest {
    @Test
    fun emailMessages() {
        assertEquals("Please enter your email", Validators.email("  "))
        assertEquals("Please enter a valid email", Validators.email("priya@"))
        assertNull(Validators.email(" priya@example.com "))
    }

    @Test
    fun passwordNeedsEightCharacters() {
        assertEquals("Password must be at least 8 characters", Validators.password("short"))
        assertNull(Validators.password("password123"))
    }
}
```

The mock-data contract test (every `mockFile` and scenario decodes into its DTO) is in each
architecture file because it uses that architecture's endpoints.
