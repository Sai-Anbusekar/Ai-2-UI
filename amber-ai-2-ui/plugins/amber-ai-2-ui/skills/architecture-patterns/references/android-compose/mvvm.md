# MVVM (Jetpack Compose)

> Templates written without a build; verified on first project build (v2.0.0).

Read `shared-foundation.md` first. Paths are relative to `app/src/main/java/com/example/demo/`.

```
com/example/demo/
├── MainActivity.kt, MainApplication.kt
├── app/                  AppContainer.kt, AppRoot.kt, LaunchOptions.kt
├── navigation/           Routes.kt, AppNavHost.kt
├── core/network/         Endpoint, ApiClient, HttpApiClient, MockApiClient, AppEnvironment, ...
├── core/network/services/<Area>Service.kt   (endpoints + DTOs + service interface/impl)
├── core/storage/ core/util/
├── designsystem/         theme/, components/
└── feature/<feature>/    <Screen>Screen.kt, <Screen>ViewModel.kt, <Screen>UiState.kt, extra composables
app/src/main/assets/mockdata/   app/src/main/res/{drawable,font}/
app/src/test/java/com/example/demo/feature/<feature>/   app/src/androidTest/java/com/example/demo/
```

## Rules

- **Screen** (`@Composable`): two layers. `LoginScreen(viewModel, onLoggedIn)` collects state with
  `collectAsStateWithLifecycle()` and events in a `LaunchedEffect`; `LoginContent(state, callbacks)`
  is stateless, previewable and holds every test tag. Screens never see `NavController`; they get
  navigation lambdas from `AppNavHost`.
- **ViewModel**: `androidx.lifecycle.ViewModel`. Owns one `MutableStateFlow<UiState>` exposed as
  `StateFlow`, mutated only with `update {}`. One-off outcomes (navigate, toast) go through a
  `Channel<Event>(Channel.BUFFERED)` exposed as `Flow`. Services come in through the constructor
  (interfaces). No `Context`, no `NavController`, no Compose imports.
- **UiState**: an immutable `data class` with defaults: inputs, field errors, loading, loaded data.
- **Navigation**: type-safe `@Serializable` routes in `Routes.kt`, one `NavHost` in `AppNavHost`.
  Sheets are app-level state rendered with `ModalBottomSheet` in `AppNavHost`.
- **Dependencies**: `AppContainer` (composition root, built by `MainApplication`) creates clients
  and services once. View models are created with `viewModel { LoginViewModel(container.authService) }`
  inside the destination, so they are scoped to the back-stack entry.
- **Unit-test seams**: view models (validation, state transitions, error mapping, events) with fake services.

## Example: Login → Home

```kotlin
// File: core/network/services/AuthService.kt
package com.example.demo.core.network.services

import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.Endpoint
import com.example.demo.core.network.HttpMethod
import com.example.demo.core.storage.TokenStore
import kotlinx.serialization.Serializable

@Serializable
data class User(val id: String, val firstName: String)

@Serializable
data class LoginRequest(val email: String, val password: String)

@Serializable
data class LoginResponse(val accessToken: String, val user: User)

object AuthEndpoints {
    fun login(body: LoginRequest): Endpoint<LoginResponse> =
        Endpoint.send<LoginRequest, LoginResponse>(
            HttpMethod.POST, "auth/login", body, mockFile = "auth_login", requiresAuth = false,
        )
}

interface AuthService {
    /** Throws ApiError. */
    suspend fun login(email: String, password: String): User
}

class AuthApiService(private val client: ApiClient, private val tokenStore: TokenStore) : AuthService {
    override suspend fun login(email: String, password: String): User {
        val response = client.send(AuthEndpoints.login(LoginRequest(email, password)))
        tokenStore.accessToken = response.accessToken
        return response.user
    }
}
```

```kotlin
// File: app/AppContainer.kt
package com.example.demo.app

import android.content.Context
import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.AppEnvironment
import com.example.demo.core.network.makeClient
import com.example.demo.core.network.services.AuthApiService
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.storage.DataStoreThemePreferences
import com.example.demo.core.storage.InMemoryThemePreferences
import com.example.demo.core.storage.InMemoryTokenStore
import com.example.demo.core.storage.KeystoreTokenStore
import com.example.demo.core.storage.ThemePreferences
import com.example.demo.core.storage.TokenStore
import com.example.demo.core.storage.settingsDataStore

/** Composition root: the only place that knows concrete types. */
class AppContainer(context: Context, val launchOptions: LaunchOptions) {
    private val appContext = context.applicationContext

    val tokenStore: TokenStore =
        if (launchOptions.isUiTesting) InMemoryTokenStore() else KeystoreTokenStore(appContext)
    val themePreferences: ThemePreferences =
        if (launchOptions.isUiTesting) InMemoryThemePreferences() else DataStoreThemePreferences(appContext.settingsDataStore)
    val apiClient: ApiClient =
        AppEnvironment.resolve(launchOptions).makeClient(appContext, tokenStore, launchOptions.mockScenarios)

    val authService: AuthService by lazy { AuthApiService(apiClient, tokenStore) }
}
```

```kotlin
// File: navigation/Routes.kt
package com.example.demo.navigation

import kotlinx.serialization.Serializable

@Serializable
data object LoginRoute

/** Pass small, serialisable values only; load anything bigger from a service by id. */
@Serializable
data class HomeRoute(val userId: String, val firstName: String)

/** Sheets/overlays (not back-stack destinations). */
enum class AppSheet { Transfer }

/** `start_route` extra for visual QA (debug builds). Uses the same sample data as the mocks. */
fun routeForLaunchValue(value: String?): Any? = when (value) {
    "login" -> LoginRoute
    "home" -> HomeRoute(userId = "u_1", firstName = "Priya")
    else -> null
}
```

```kotlin
// File: navigation/AppNavHost.kt
package com.example.demo.navigation

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.toRoute
import com.example.demo.app.AppContainer
import com.example.demo.core.network.services.User
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.feature.home.HomeScreen
import com.example.demo.feature.home.HomeViewModel
import com.example.demo.feature.home.TransferSheet
import com.example.demo.feature.login.LoginScreen
import com.example.demo.feature.login.LoginViewModel
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppNavHost(container: AppContainer, navController: NavHostController = rememberNavController()) {
    val startDestination: Any = remember { routeForLaunchValue(container.launchOptions.startRoute) ?: LoginRoute }
    var sheet by rememberSaveable { mutableStateOf<AppSheet?>(null) }
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val closeSheet: () -> Unit = {
        scope.launch { sheetState.hide() }.invokeOnCompletion { sheet = null }
    }

    NavHost(navController = navController, startDestination = startDestination) {
        composable<LoginRoute> {
            val viewModel = viewModel { LoginViewModel(container.authService) }
            LoginScreen(
                viewModel = viewModel,
                onLoggedIn = { user ->
                    navController.navigate(HomeRoute(user.id, user.firstName)) {
                        popUpTo<LoginRoute> { inclusive = true }   // back from Home leaves the app
                    }
                },
            )
        }
        composable<HomeRoute> { entry ->
            val route = entry.toRoute<HomeRoute>()
            val viewModel = viewModel { HomeViewModel(User(route.userId, route.firstName)) }
            HomeScreen(viewModel = viewModel, onTransfer = { sheet = AppSheet.Transfer })
        }
    }

    sheet?.let { current ->
        ModalBottomSheet(
            onDismissRequest = { sheet = null },
            sheetState = sheetState,
            shape = RoundedCornerShape(topStart = AppRadius.sheet, topEnd = AppRadius.sheet),
            containerColor = AppTheme.colors.surface,
            modifier = Modifier.testTag("sheet.${current.name.lowercase()}"),
        ) {
            when (current) {
                AppSheet.Transfer -> TransferSheet(onClose = closeSheet)
            }
        }
    }
}
```

`AppRoot`, `MainActivity` and `MainApplication` are exactly as in `shared-foundation.md`.

```kotlin
// File: feature/login/LoginUiState.kt
package com.example.demo.feature.login

import com.example.demo.core.network.services.User

data class LoginUiState(
    val email: String = "",
    val password: String = "",
    val emailError: String? = null,
    val passwordError: String? = null,
    val formError: String? = null,
    val isLoading: Boolean = false,
)

sealed interface LoginEvent {
    data class LoggedIn(val user: User) : LoginEvent
}
```

```kotlin
// File: feature/login/LoginViewModel.kt
package com.example.demo.feature.login

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.demo.core.network.ApiError
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.util.Validators
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class LoginViewModel(private val authService: AuthService) : ViewModel() {
    private val _uiState = MutableStateFlow(LoginUiState())
    val uiState: StateFlow<LoginUiState> = _uiState.asStateFlow()

    private val _events = Channel<LoginEvent>(Channel.BUFFERED)
    val events: Flow<LoginEvent> = _events.receiveAsFlow()

    fun onEmailChange(value: String) {
        _uiState.update { it.copy(email = value) }
    }

    fun onPasswordChange(value: String) {
        _uiState.update { it.copy(password = value) }
    }

    fun submit() {
        val current = _uiState.value
        if (current.isLoading) return
        val emailError = Validators.email(current.email)
        val passwordError = Validators.password(current.password)
        _uiState.update { it.copy(emailError = emailError, passwordError = passwordError, formError = null) }
        if (emailError != null || passwordError != null) return

        _uiState.update { it.copy(isLoading = true) }
        viewModelScope.launch {
            try {
                val user = authService.login(current.email.trim(), current.password)
                _uiState.update { it.copy(isLoading = false) }
                _events.send(LoginEvent.LoggedIn(user))
            } catch (e: ApiError) {
                _uiState.update { it.copy(isLoading = false, formError = e.userMessage, password = "") }
            }
        }
    }
}
```

```kotlin
// File: feature/login/LoginScreen.kt
package com.example.demo.feature.login

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.demo.core.network.services.User
import com.example.demo.designsystem.components.AppTextField
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

@Composable
fun LoginScreen(viewModel: LoginViewModel, onLoggedIn: (User) -> Unit) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val currentOnLoggedIn by rememberUpdatedState(onLoggedIn)
    LaunchedEffect(viewModel) {
        viewModel.events.collect { event ->
            when (event) {
                is LoginEvent.LoggedIn -> currentOnLoggedIn(event.user)
            }
        }
    }
    LoginContent(
        state = state,
        onEmailChange = viewModel::onEmailChange,
        onPasswordChange = viewModel::onPasswordChange,
        onSubmit = viewModel::submit,
    )
}

@Composable
fun LoginContent(
    state: LoginUiState,
    onEmailChange: (String) -> Unit,
    onPasswordChange: (String) -> Unit,
    onSubmit: () -> Unit,
) {
    val colors = AppTheme.colors
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(colors.background)          // edge to edge, behind the status bar
            .safeDrawingPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.l),
    ) {
        Text("Welcome back", style = AppTextStyles.title1, color = colors.textPrimary,
            modifier = Modifier.testTag("login.title"))
        AppTextField(
            value = state.email, onValueChange = onEmailChange, placeholder = "Email",
            testTag = "login.email", error = state.emailError, keyboardType = KeyboardType.Email,
        )
        AppTextField(
            value = state.password, onValueChange = onPasswordChange, placeholder = "Password",
            testTag = "login.password", error = state.passwordError, isSecure = true,
            imeAction = ImeAction.Done, keyboardActions = KeyboardActions(onDone = { onSubmit() }),
        )
        state.formError?.let {
            Text(it, style = AppTextStyles.caption, color = colors.error, modifier = Modifier.testTag("login.formError"))
        }
        PrimaryButton(
            text = "Log in", onClick = onSubmit, isLoading = state.isLoading,
            modifier = Modifier.testTag("login.submit"),
        )
    }
}

@Preview(widthDp = 393, heightDp = 852)
@Composable
private fun LoginContentPreview() {
    AppTheme { LoginContent(LoginUiState(emailError = "Please enter your email"), {}, {}, {}) }
}
```

```kotlin
// File: feature/home/HomeViewModel.kt
package com.example.demo.feature.home

import androidx.lifecycle.ViewModel
import com.example.demo.core.network.services.User
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

data class HomeUiState(val greeting: String)

class HomeViewModel(user: User) : ViewModel() {
    private val _uiState = MutableStateFlow(HomeUiState(greeting = "Hi, ${user.firstName}"))
    val uiState: StateFlow<HomeUiState> = _uiState.asStateFlow()
}
```

```kotlin
// File: feature/home/HomeScreen.kt
package com.example.demo.feature.home

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

@Composable
fun HomeScreen(viewModel: HomeViewModel, onTransfer: () -> Unit) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    HomeContent(state, onTransfer)
}

@Composable
fun HomeContent(state: HomeUiState, onTransfer: () -> Unit) {
    val colors = AppTheme.colors
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(colors.background)
            .safeDrawingPadding()
            .padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.m),
    ) {
        Text(state.greeting, style = AppTextStyles.title1, color = colors.textPrimary,
            modifier = Modifier.testTag("home.greeting"))
        PrimaryButton("Transfer", onClick = onTransfer, modifier = Modifier.testTag("home.transfer"))
    }
}

@Preview(widthDp = 393, heightDp = 852)
@Composable
private fun HomeContentPreview() {
    AppTheme { HomeContent(HomeUiState("Hi, Priya"), onTransfer = {}) }
}
```

```kotlin
// File: feature/home/TransferSheet.kt
package com.example.demo.feature.home

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

/** Replace with the HTML sheet's content; the sheet height follows its content (skipPartiallyExpanded). */
@Composable
fun TransferSheet(onClose: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxWidth().padding(AppSpacing.l).navigationBarsPadding(),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.m),
    ) {
        Text("Transfer", style = AppTextStyles.title1, color = AppTheme.colors.textPrimary,
            modifier = Modifier.testTag("transfer.title"))
        PrimaryButton("Close", onClick = onClose, modifier = Modifier.testTag("transfer.close"))
    }
}
```

## Tests

`MainDispatcherRule` is in `app/src/test/java/com/example/demo/testutil/` (written by `create_project.py`).

```kotlin
// File: app/src/test/java/com/example/demo/feature/login/LoginViewModelTest.kt
package com.example.demo.feature.login

import app.cash.turbine.test
import com.example.demo.core.network.ApiError
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.network.services.User
import com.example.demo.testutil.MainDispatcherRule
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

private class FakeAuthService(var result: Result<User>) : AuthService {
    val calls = mutableListOf<Pair<String, String>>()
    override suspend fun login(email: String, password: String): User {
        calls += email to password
        return result.getOrThrow()
    }
}

class LoginViewModelTest {
    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private val priya = User(id = "u_1", firstName = "Priya")

    // US-01 AC2: empty email shows an error and does not call the API
    @Test
    fun submitWithEmptyEmailShowsErrorAndSkipsService() = runTest {
        val service = FakeAuthService(Result.success(priya))
        val sut = LoginViewModel(service)
        sut.onPasswordChange("password123")

        sut.submit()

        assertEquals("Please enter your email", sut.uiState.value.emailError)
        assertTrue(service.calls.isEmpty())
    }

    // US-01 AC1: valid credentials emit LoggedIn with the user
    @Test
    fun validLoginEmitsLoggedInEvent() = runTest {
        val sut = LoginViewModel(FakeAuthService(Result.success(priya)))
        sut.onEmailChange("priya@example.com")
        sut.onPasswordChange("password123")

        sut.events.test {
            sut.submit()
            assertEquals(LoginEvent.LoggedIn(priya), awaitItem())
        }
        assertFalse(sut.uiState.value.isLoading)
        assertNull(sut.uiState.value.formError)
    }

    // US-01 AC3: wrong credentials show the server message and clear the password
    @Test
    fun wrongCredentialsShowServerMessageAndClearPassword() = runTest {
        val sut = LoginViewModel(FakeAuthService(Result.failure(ApiError.Http(401, "Email or password is incorrect"))))
        sut.onEmailChange("priya@example.com")
        sut.onPasswordChange("wrongpass1")

        sut.submit()

        assertEquals("Email or password is incorrect", sut.uiState.value.formError)
        assertEquals("", sut.uiState.value.password)
        assertFalse(sut.uiState.value.isLoading)
    }
}
```

```kotlin
// File: app/src/test/java/com/example/demo/core/network/MockDataContractTest.kt
package com.example.demo.core.network

import com.example.demo.core.network.services.AuthEndpoints
import com.example.demo.core.network.services.LoginRequest
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** Every mock file and scenario decodes into its DTO (catches drift between mocks and models). */
class MockDataContractTest {
    private val source = FileMockDataSource(File("src/main/assets/mockdata"))

    @Test
    fun loginMockDecodesAndErrorScenarioThrows() = runTest {
        val ok = MockApiClient(source, latencyMs = 0)
        assertEquals("Priya", ok.send(AuthEndpoints.login(LoginRequest("a@b.co", "x"))).user.firstName)

        val failing = MockApiClient(source, latencyMs = 0, scenarios = mapOf("auth_login" to "invalid_credentials"))
        val error = runCatching { failing.send(AuthEndpoints.login(LoginRequest("a@b.co", "x"))) }.exceptionOrNull()
        assertEquals(ApiError.Http(401, "Email or password is incorrect"), error)   // public endpoint: not Unauthorized
    }
}
```

```kotlin
// File: app/src/androidTest/java/com/example/demo/LoginFlowTest.kt
package com.example.demo

import android.content.Intent
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.example.demo.app.LaunchOptions
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LoginFlowTest {
    @get:Rule
    val composeRule = createEmptyComposeRule()

    private fun launch(vararg extras: Pair<String, String>): ActivityScenario<MainActivity> {
        val intent = Intent(ApplicationProvider.getApplicationContext(), MainActivity::class.java)
            .putExtra(LaunchOptions.EXTRA_USE_MOCK_API, true)
            .putExtra(LaunchOptions.EXTRA_UI_TESTING, true)
        extras.forEach { (key, value) -> intent.putExtra(key, value) }
        return ActivityScenario.launch(intent)
    }

    private fun waitForTag(tag: String) {
        composeRule.waitUntil(timeoutMillis = 10_000) {
            composeRule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun logIn(password: String) {
        waitForTag("login.email")
        composeRule.onNodeWithTag("login.email").performTextInput("priya@example.com")
        composeRule.onNodeWithTag("login.password").performTextInput(password)
        composeRule.onNodeWithTag("login.submit").performClick()
    }

    // US-01 AC1
    @Test
    fun validLoginShowsHomeGreeting() {
        launch().use {
            logIn("password123")
            waitForTag("home.greeting")
            composeRule.onNodeWithTag("home.greeting").assertTextEquals("Hi, Priya")
        }
    }

    // US-01 AC3 (mock error scenario)
    @Test
    fun wrongCredentialsShowServerMessage() {
        launch(LaunchOptions.EXTRA_MOCK_SCENARIO to "auth_login=invalid_credentials").use {
            logIn("wrongpass1")
            waitForTag("login.formError")
            composeRule.onNodeWithTag("login.formError").assertTextEquals("Email or password is incorrect")
        }
    }

    // Home → Transfer sheet opens and closes
    @Test
    fun transferSheetOpensFromHome() {
        launch(LaunchOptions.EXTRA_START_ROUTE to "home").use {
            waitForTag("home.transfer")
            composeRule.onNodeWithTag("home.transfer").performClick()
            waitForTag("transfer.title")
            composeRule.onNodeWithTag("transfer.close").performClick()
            composeRule.waitUntil(10_000) {
                composeRule.onAllNodesWithTag("transfer.title").fetchSemanticsNodes().isEmpty()
            }
        }
    }
}
```

## Common mistakes

- Creating the view model with `LoginViewModel(...)` directly in a composable: it is recreated on
  every recomposition and loses state on rotation. Use `viewModel { ... }` inside the destination.
- Passing `NavController` into screens or view models. Pass lambdas (`onLoggedIn`, `onTransfer`).
- Exposing `MutableStateFlow` or mutating `_uiState.value = _uiState.value.copy(...)` from several
  coroutines (lost updates). Use `update {}`.
- `collectAsState()` instead of `collectAsStateWithLifecycle()` (keeps collecting in the background).
- Navigation events as a `SharedFlow(replay = 0)`: events sent before the screen collects are lost.
  Use a buffered `Channel` (or model the outcome as state and consume it).
- `catch (e: Exception)` around suspend calls swallows `CancellationException`. Catch `ApiError`
  (clients wrap everything else) or rethrow `CancellationException`.
- One giant `AppViewModel`. One view model per screen; share data through services.
