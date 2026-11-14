# MVVM (Compose Multiplatform)

> Status: **Templates written without a build; verified on first project build (v2.0.0).**

```
composeApp/src/commonMain/kotlin/<pkg>/
├── App.kt
├── app/                    PlatformContext, LaunchOptions, AppDependencies (composition root)
├── navigation/             Routes.kt, AppNavHost.kt
├── core/network/           Endpoint, ApiClient, KtorApiClient, MockApiClient, AppEnvironment, …
├── core/network/services/  <Area>Service.kt (DTOs + endpoints + service interface + implementation)
├── core/storage/  core/util/
├── designsystem/           theme/, components/
└── features/<feature>/     ui/ (Screen + content + sheets), viewmodel/, model/ (UiState, feature types)
composeApp/src/commonTest/kotlin/<pkg>/features/<feature>/          view-model tests + fakes
composeApp/src/iosTest/…/features/<feature>/  + androidInstrumentedTest/…   Compose UI tests (same file)
```

## Rules

- **Screen** (`ui/<Name>Screen.kt`): collects `viewModel.state` with `collectAsStateWithLifecycle()`,
  forwards events (`viewModel::submit`), and turns outcome state into navigation callbacks
  (`onLoggedIn(user)`). Layout goes in a stateless `<Name>Content(state, callbacks…)` so previews and
  UI tests can render any state.
- **ViewModel** (`viewmodel/`): `androidx.lifecycle.ViewModel` (multiplatform) in `commonMain`. It
  owns one `MutableStateFlow<UiState>` exposed as `StateFlow`, launches work in `viewModelScope`,
  calls services through interfaces injected in its constructor, and maps errors with
  `userMessage()`. It never references `NavController`, Compose or platform APIs.
- **UiState** (`model/`): an immutable `data class` with every input, error, loading flag and outcome.
- **Services** (`core/network/services/`): `@Serializable` DTOs that match the API JSON, an
  `<Area>Endpoints` object and an `interface <Area>Service` plus `<Area>ApiService` over `ApiClient`.
- **Navigation**: `@Serializable` routes in `navigation/Routes.kt`, one `NavHost` in `AppNavHost`.
  View models are created there with `viewModel { … }` (scoped to the back-stack entry).
- **Dependencies**: `AppDependencies` builds clients and services once. Screens never reach for globals.
- **Tests**: view models in `commonTest` with fakes (`runTest` + `Dispatchers.setMain`). Screens with
  `runComposeUiTest` in `iosTest` and `androidInstrumentedTest` (identical file).

## Example: Login → Home

```kotlin
// File: core/network/services/AuthService.kt
package com.example.demo.core.network.services

import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.Endpoint
import com.example.demo.core.network.HttpMethod
import com.example.demo.core.network.jsonBody
import com.example.demo.core.storage.TokenStore
import kotlinx.serialization.Serializable

@Serializable
data class User(val id: String, val firstName: String)

@Serializable
data class LoginRequest(val email: String, val password: String)

@Serializable
data class LoginResponse(val accessToken: String, val user: User)

object AuthEndpoints {
    fun login(body: LoginRequest) = Endpoint(
        path = "auth/login",
        responseSerializer = LoginResponse.serializer(),
        mockFile = "auth_login",
        method = HttpMethod.POST,
        body = jsonBody(body),
        requiresAuth = false,
    )
}

interface AuthService {
    suspend fun login(email: String, password: String): User
}

class AuthApiService(
    private val client: ApiClient,
    private val tokenStore: TokenStore,
) : AuthService {
    override suspend fun login(email: String, password: String): User {
        val response = client.send(AuthEndpoints.login(LoginRequest(email, password)))
        tokenStore.accessToken = response.accessToken
        return response.user
    }
}
```

```kotlin
// File: app/AppDependencies.kt
package com.example.demo.app

import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.AppEnvironment
import com.example.demo.core.network.makeClient
import com.example.demo.core.network.services.AuthApiService
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.storage.InMemoryTokenStore
import com.example.demo.core.storage.ThemePreferences
import com.example.demo.core.storage.TokenStore
import com.example.demo.core.storage.createSecureTokenStore
import com.russhwolf.settings.Settings

/** Composition root: built once in App(). */
class AppDependencies(context: PlatformContext) {
    val launchOptions: LaunchOptions = readLaunchOptions(context)
    val tokenStore: TokenStore =
        if (launchOptions.isUiTesting) InMemoryTokenStore() else createSecureTokenStore(context)
    val themePreferences = ThemePreferences(Settings())
    val apiClient: ApiClient = AppEnvironment.resolve(launchOptions).makeClient(tokenStore, launchOptions)
    val authService: AuthService = AuthApiService(apiClient, tokenStore)
}
```

```kotlin
// File: navigation/Routes.kt
package com.example.demo.navigation

import kotlinx.serialization.Serializable

@Serializable
data object LoginRoute

@Serializable
data class HomeRoute(val userId: String, val firstName: String)

/** `start_route` / `-start-route` values for visual QA (debug builds). Same sample data as the mocks. */
fun routeForLaunchValue(value: String): Any? = when (value) {
    "login" -> LoginRoute
    "home" -> HomeRoute(userId = "u_1", firstName = "Priya")
    else -> null
}
```

```kotlin
// File: navigation/AppNavHost.kt
package com.example.demo.navigation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.toRoute
import com.example.demo.app.AppDependencies
import com.example.demo.core.network.services.User
import com.example.demo.features.home.ui.HomeScreen
import com.example.demo.features.home.viewmodel.HomeViewModel
import com.example.demo.features.login.ui.LoginScreen
import com.example.demo.features.login.viewmodel.LoginViewModel

@Composable
fun AppNavHost(
    dependencies: AppDependencies,
    navController: NavHostController = rememberNavController(),
) {
    val startDestination: Any = remember {
        dependencies.launchOptions.startRoute?.let(::routeForLaunchValue) ?: LoginRoute
    }
    NavHost(navController = navController, startDestination = startDestination) {
        composable<LoginRoute> {
            val viewModel = viewModel { LoginViewModel(dependencies.authService) }
            LoginScreen(
                viewModel = viewModel,
                onLoggedIn = { user ->
                    navController.navigate(HomeRoute(userId = user.id, firstName = user.firstName)) {
                        popUpTo<LoginRoute> { inclusive = true }
                    }
                },
            )
        }
        composable<HomeRoute> { entry ->
            val route = entry.toRoute<HomeRoute>()
            val viewModel = viewModel { HomeViewModel(User(id = route.userId, firstName = route.firstName)) }
            HomeScreen(viewModel = viewModel)
        }
    }
}
```

```kotlin
// File: features/login/model/LoginUiState.kt
package com.example.demo.features.login.model

import com.example.demo.core.network.services.User

data class LoginUiState(
    val email: String = "",
    val password: String = "",
    val emailError: String? = null,
    val passwordError: String? = null,
    val formError: String? = null,
    val isLoading: Boolean = false,
    val loggedInUser: User? = null,
)
```

```kotlin
// File: features/login/viewmodel/LoginViewModel.kt
package com.example.demo.features.login.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.network.userMessage
import com.example.demo.core.util.Validators
import com.example.demo.features.login.model.LoginUiState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class LoginViewModel(private val authService: AuthService) : ViewModel() {
    private val _state = MutableStateFlow(LoginUiState())
    val state: StateFlow<LoginUiState> = _state.asStateFlow()

    fun onEmailChange(value: String) = _state.update { it.copy(email = value) }

    fun onPasswordChange(value: String) = _state.update { it.copy(password = value) }

    fun submit() {
        val current = _state.value
        if (current.isLoading) return
        val emailError = Validators.email(current.email)
        val passwordError = Validators.password(current.password)
        _state.update { it.copy(emailError = emailError, passwordError = passwordError, formError = null) }
        if (emailError != null || passwordError != null) return

        _state.update { it.copy(isLoading = true) }
        viewModelScope.launch {
            try {
                val user = authService.login(current.email.trim(), current.password)
                _state.update { it.copy(isLoading = false, loggedInUser = user) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _state.update { it.copy(isLoading = false, formError = e.userMessage(), password = "") }
            }
        }
    }
}
```

```kotlin
// File: features/login/ui/LoginScreen.kt
package com.example.demo.features.login.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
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
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.demo.core.network.services.User
import com.example.demo.designsystem.components.AppTextField
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.features.login.model.LoginUiState
import com.example.demo.features.login.viewmodel.LoginViewModel
import org.jetbrains.compose.ui.tooling.preview.Preview

@Composable
fun LoginScreen(viewModel: LoginViewModel, onLoggedIn: (User) -> Unit) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val currentOnLoggedIn by rememberUpdatedState(onLoggedIn)
    LaunchedEffect(state.loggedInUser) {
        state.loggedInUser?.let { currentOnLoggedIn(it) }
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
            .background(colors.background)
            .verticalScroll(rememberScrollState())
            .safeDrawingPadding()
            .padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.l),
    ) {
        Text("Welcome back", style = AppTheme.typography.title1, color = colors.textPrimary)
        AppTextField(
            value = state.email,
            onValueChange = onEmailChange,
            placeholder = "Email",
            testTag = "login.email",
            error = state.emailError,
            keyboardType = KeyboardType.Email,
        )
        AppTextField(
            value = state.password,
            onValueChange = onPasswordChange,
            placeholder = "Password",
            testTag = "login.password",
            error = state.passwordError,
            isSecure = true,
            imeAction = ImeAction.Done,
        )
        state.formError?.let { message ->
            Text(
                message,
                style = AppTheme.typography.caption,
                color = colors.error,
                modifier = Modifier.testTag("login.formError"),
            )
        }
        PrimaryButton(
            text = "Log in",
            onClick = onSubmit,
            isLoading = state.isLoading,
            modifier = Modifier.testTag("login.submit"),
        )
    }
}

@Preview
@Composable
private fun LoginContentPreview() {
    AppTheme {
        LoginContent(LoginUiState(emailError = "Please enter your email"), {}, {}, {})
    }
}
```

```kotlin
// File: features/home/viewmodel/HomeViewModel.kt
package com.example.demo.features.home.viewmodel

import androidx.lifecycle.ViewModel
import com.example.demo.core.network.services.User
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class HomeViewModel(val user: User) : ViewModel() {
    val greeting: String = "Hi, ${user.firstName}"

    private val _isTransferSheetVisible = MutableStateFlow(false)
    val isTransferSheetVisible: StateFlow<Boolean> = _isTransferSheetVisible.asStateFlow()

    fun onTransferClick() {
        _isTransferSheetVisible.value = true
    }

    fun onTransferSheetDismiss() {
        _isTransferSheetVisible.value = false
    }
}
```

```kotlin
// File: features/home/ui/HomeScreen.kt
package com.example.demo.features.home.ui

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
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.features.home.viewmodel.HomeViewModel

@Composable
fun HomeScreen(viewModel: HomeViewModel) {
    val showTransfer by viewModel.isTransferSheetVisible.collectAsStateWithLifecycle()
    HomeContent(greeting = viewModel.greeting, onTransferClick = viewModel::onTransferClick)
    if (showTransfer) {
        TransferSheet(onDismiss = viewModel::onTransferSheetDismiss)
    }
}

@Composable
fun HomeContent(greeting: String, onTransferClick: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AppTheme.colors.background)
            .safeDrawingPadding()
            .padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.m),
    ) {
        Text(
            greeting,
            style = AppTheme.typography.title1,
            color = AppTheme.colors.textPrimary,
            modifier = Modifier.testTag("home.greeting"),
        )
        PrimaryButton(text = "Transfer", onClick = onTransferClick, modifier = Modifier.testTag("home.transfer"))
    }
}
```

```kotlin
// File: features/home/ui/TransferSheet.kt
package com.example.demo.features.home.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTheme

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TransferSheet(onDismiss: () -> Unit) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        shape = RoundedCornerShape(topStart = AppRadius.sheet, topEnd = AppRadius.sheet),
        containerColor = AppTheme.colors.surface,
        modifier = Modifier.testTag("transfer.sheet"),
    ) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(AppSpacing.l).navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(AppSpacing.m),
        ) {
            // Replace with the sheet's content from Screen_Specifications.md.
            Text(
                "Transfer",
                style = AppTheme.typography.title1,
                color = AppTheme.colors.textPrimary,
                modifier = Modifier.testTag("transfer.title"),
            )
        }
    }
}
```

## Tests

```kotlin
// File: commonTest:features/login/FakeAuthService.kt
package com.example.demo.features.login

import com.example.demo.core.network.services.AuthService
import com.example.demo.core.network.services.User

class FakeAuthService(var result: Result<User>) : AuthService {
    val calls = mutableListOf<Pair<String, String>>()

    override suspend fun login(email: String, password: String): User {
        calls += email to password
        return result.getOrThrow()
    }
}
```

```kotlin
// File: commonTest:features/login/LoginViewModelTest.kt
package com.example.demo.features.login

import com.example.demo.core.network.ApiException
import com.example.demo.core.network.services.User
import com.example.demo.features.login.viewmodel.LoginViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import kotlin.test.AfterTest
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class LoginViewModelTest {
    private val priya = User(id = "u_1", firstName = "Priya")

    @BeforeTest
    fun setUp() = Dispatchers.setMain(StandardTestDispatcher())

    @AfterTest
    fun tearDown() = Dispatchers.resetMain()

    // US-01 AC2: empty email shows an error and does not call the API
    @Test
    fun submitWithEmptyEmailShowsErrorAndSkipsService() = runTest {
        val service = FakeAuthService(Result.success(priya))
        val sut = LoginViewModel(service)
        sut.onPasswordChange("password123")

        sut.submit()
        advanceUntilIdle()

        assertEquals("Please enter your email", sut.state.value.emailError)
        assertTrue(service.calls.isEmpty())
        assertNull(sut.state.value.loggedInUser)
    }

    // US-01 AC1: valid credentials log in
    @Test
    fun submitWithValidCredentialsLogsIn() = runTest {
        val service = FakeAuthService(Result.success(priya))
        val sut = LoginViewModel(service)
        sut.onEmailChange(" priya@example.com ")
        sut.onPasswordChange("password123")

        sut.submit()
        advanceUntilIdle()

        assertEquals(listOf("priya@example.com" to "password123"), service.calls)
        assertEquals(priya, sut.state.value.loggedInUser)
        assertFalse(sut.state.value.isLoading)
    }

    // US-01 AC3: wrong credentials show the server message and clear the password
    @Test
    fun submitWithWrongCredentialsShowsServerMessage() = runTest {
        val service = FakeAuthService(Result.failure(ApiException.Http(401, "Email or password is incorrect")))
        val sut = LoginViewModel(service)
        sut.onEmailChange("priya@example.com")
        sut.onPasswordChange("wrongpass1")

        sut.submit()
        advanceUntilIdle()

        assertEquals("Email or password is incorrect", sut.state.value.formError)
        assertEquals("", sut.state.value.password)
        assertNull(sut.state.value.loggedInUser)
    }
}
```

The same Compose UI test file runs on the iOS simulator (`iosSimulatorArm64Test`) and on an
Android device (`connectedAndroidTest`). `androidInstrumentedTest` can't see `commonTest`, so the
stub lives inside the test class.

```kotlin
// File: iosTest:features/login/LoginScreenUiTest.kt
// Also: androidInstrumentedTest:features/login/LoginScreenUiTest.kt
package com.example.demo.features.login

import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.runComposeUiTest
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.network.services.User
import com.example.demo.core.storage.ThemeMode
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.features.login.ui.LoginScreen
import com.example.demo.features.login.viewmodel.LoginViewModel
import kotlin.test.Test
import kotlin.test.assertEquals

@OptIn(ExperimentalTestApi::class)
class LoginScreenUiTest {
    private class StubAuthService(private val result: Result<User>) : AuthService {
        override suspend fun login(email: String, password: String): User = result.getOrThrow()
    }

    private val priya = User(id = "u_1", firstName = "Priya")

    // US-01 AC2
    @Test
    fun emptySubmitShowsEmailError() = runComposeUiTest {
        val viewModel = LoginViewModel(StubAuthService(Result.success(priya)))
        setContent { AppTheme(ThemeMode.LIGHT) { LoginScreen(viewModel = viewModel, onLoggedIn = {}) } }

        onNodeWithTag("login.submit").performClick()

        onNodeWithTag("login.email.error").assertTextEquals("Please enter your email")
    }

    // US-01 AC1
    @Test
    fun validLoginReportsTheUser() = runComposeUiTest {
        var loggedIn: User? = null
        val viewModel = LoginViewModel(StubAuthService(Result.success(priya)))
        setContent { AppTheme(ThemeMode.LIGHT) { LoginScreen(viewModel = viewModel, onLoggedIn = { loggedIn = it }) } }

        onNodeWithTag("login.email").performTextInput("priya@example.com")
        onNodeWithTag("login.password").performTextInput("password123")
        onNodeWithTag("login.submit").performClick()

        waitUntil(timeoutMillis = 5_000) { loggedIn != null }
        assertEquals("Priya", loggedIn?.firstName)
    }
}
```

## Common mistakes

- Creating the view model in the screen with `remember { LoginViewModel(...) }`. It doesn't
  survive configuration changes and is never cleared. Use `viewModel { }` in `AppNavHost`.
- Passing `NavController` into a view model or a screen. Screens take callbacks, and `AppNavHost` navigates.
- Exposing `MutableStateFlow` or several loose flows. Expose one `StateFlow<UiState>` per screen.
- `catch (e: Exception)` without rethrowing `CancellationException`: it breaks cancellation when
  the user leaves the screen.
- Re-navigating on recomposition. The outcome is consumed in `LaunchedEffect(state.loggedInUser)`,
  and the source screen is popped (`popUpTo<LoginRoute> { inclusive = true }`).
- Putting large objects in routes. Pass IDs and small values, and load the rest on the destination.
