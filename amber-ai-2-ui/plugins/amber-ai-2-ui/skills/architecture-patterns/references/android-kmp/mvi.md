# MVI (Compose Multiplatform)

> Status: **Templates written without a build; verified on first project build (v2.0.0).**

```
composeApp/src/commonMain/kotlin/<pkg>/
├── App.kt
├── app/                    PlatformContext, LaunchOptions, AppDependencies
├── navigation/             Routes.kt, AppNavHost.kt
├── core/mvi/               MviViewModel.kt (state + intents + one-shot effects)
├── core/network/ …         core/network/services/<Area>Service.kt
├── core/storage/  core/util/  designsystem/
└── features/<feature>/
    ├── contract/           <Name>Contract.kt: State, Intent, Effect, Result + Reducer (pure)
    ├── viewmodel/          <Name>ViewModel.kt: intent → work → Result → reduce → State / Effect
    └── ui/                 <Name>Screen.kt (+ <Name>Content, sheets)
```

## Rules

- **One-way flow**: UI sends `Intent` → `ViewModel.onIntent` → (async work) → `Result` →
  `Reducer.reduce(state, result)` → new `State`. Things that must happen exactly once (navigate,
  toast, open a share sheet) are `Effect`s on a `Channel`, never state flags.
- **State**: one immutable `data class` per screen. The screen renders only from it.
- **Reducer**: a pure function in the contract file, with no coroutines, services or time. Most
  of the logic tests target it directly.
- **ViewModel**: extends `MviViewModel<State, Intent, Effect>` in `commonMain`. It validates,
  calls services (interfaces injected in its constructor), turns outcomes into `Result`s and `Effect`s.
- **Screen**: `collectAsStateWithLifecycle()` for state, `LaunchedEffect(viewModel) { effects.collect {…} }`
  for effects, and turns effects into navigation callbacks. Layout goes in a stateless
  `<Name>Content(state, onIntent)`.
- **Navigation**: `@Serializable` routes and one `AppNavHost` (same as MVVM). View models come from `viewModel { }` there.
- **Tests**: reducer (pure), view model (`runTest`, fake service, assert state + `effects.first()`),
  and screen (`runComposeUiTest` in `iosTest` + `androidInstrumentedTest`).

## Example: Login → Home

```kotlin
// File: core/mvi/MviViewModel.kt
package com.example.demo.core.mvi

import androidx.lifecycle.ViewModel
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update

/** Base for every screen: one StateFlow of state, one Channel of one-shot effects. */
abstract class MviViewModel<S, I, E>(initialState: S) : ViewModel() {
    private val _state = MutableStateFlow(initialState)
    val state: StateFlow<S> = _state.asStateFlow()

    private val _effects = Channel<E>(Channel.BUFFERED)
    val effects: Flow<E> = _effects.receiveAsFlow()

    protected val currentState: S get() = _state.value

    abstract fun onIntent(intent: I)

    protected fun setState(transform: (S) -> S) = _state.update(transform)

    protected fun sendEffect(effect: E) {
        _effects.trySend(effect)
    }
}
```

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
                onNavigateHome = { user ->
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
// File: features/login/contract/LoginContract.kt
package com.example.demo.features.login.contract

import com.example.demo.core.network.services.User

data class LoginState(
    val email: String = "",
    val password: String = "",
    val emailError: String? = null,
    val passwordError: String? = null,
    val formError: String? = null,
    val isLoading: Boolean = false,
)

sealed interface LoginIntent {
    data class EmailChanged(val value: String) : LoginIntent
    data class PasswordChanged(val value: String) : LoginIntent
    data object Submit : LoginIntent
}

sealed interface LoginEffect {
    data class NavigateHome(val user: User) : LoginEffect
}

/** What happened. Produced by the view model, consumed only by [LoginReducer]. */
sealed interface LoginResult {
    data class EmailChanged(val value: String) : LoginResult
    data class PasswordChanged(val value: String) : LoginResult
    data class Validated(val emailError: String?, val passwordError: String?) : LoginResult
    data object Loading : LoginResult
    data object Succeeded : LoginResult
    data class Failed(val message: String) : LoginResult
}

object LoginReducer {
    fun reduce(state: LoginState, result: LoginResult): LoginState = when (result) {
        is LoginResult.EmailChanged -> state.copy(email = result.value)
        is LoginResult.PasswordChanged -> state.copy(password = result.value)
        is LoginResult.Validated -> state.copy(
            emailError = result.emailError,
            passwordError = result.passwordError,
            formError = null,
        )
        LoginResult.Loading -> state.copy(isLoading = true, formError = null)
        LoginResult.Succeeded -> state.copy(isLoading = false)
        is LoginResult.Failed -> state.copy(isLoading = false, formError = result.message, password = "")
    }
}
```

```kotlin
// File: features/login/viewmodel/LoginViewModel.kt
package com.example.demo.features.login.viewmodel

import androidx.lifecycle.viewModelScope
import com.example.demo.core.mvi.MviViewModel
import com.example.demo.core.network.services.AuthService
import com.example.demo.core.network.userMessage
import com.example.demo.core.util.Validators
import com.example.demo.features.login.contract.LoginEffect
import com.example.demo.features.login.contract.LoginIntent
import com.example.demo.features.login.contract.LoginReducer
import com.example.demo.features.login.contract.LoginResult
import com.example.demo.features.login.contract.LoginState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

class LoginViewModel(
    private val authService: AuthService,
) : MviViewModel<LoginState, LoginIntent, LoginEffect>(LoginState()) {

    override fun onIntent(intent: LoginIntent) {
        when (intent) {
            is LoginIntent.EmailChanged -> dispatch(LoginResult.EmailChanged(intent.value))
            is LoginIntent.PasswordChanged -> dispatch(LoginResult.PasswordChanged(intent.value))
            LoginIntent.Submit -> submit()
        }
    }

    private fun submit() {
        val state = currentState
        if (state.isLoading) return
        val emailError = Validators.email(state.email)
        val passwordError = Validators.password(state.password)
        dispatch(LoginResult.Validated(emailError, passwordError))
        if (emailError != null || passwordError != null) return

        dispatch(LoginResult.Loading)
        viewModelScope.launch {
            try {
                val user = authService.login(state.email.trim(), state.password)
                dispatch(LoginResult.Succeeded)
                sendEffect(LoginEffect.NavigateHome(user))
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                dispatch(LoginResult.Failed(e.userMessage()))
            }
        }
    }

    private fun dispatch(result: LoginResult) = setState { LoginReducer.reduce(it, result) }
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
import com.example.demo.features.login.contract.LoginEffect
import com.example.demo.features.login.contract.LoginIntent
import com.example.demo.features.login.contract.LoginState
import com.example.demo.features.login.viewmodel.LoginViewModel
import org.jetbrains.compose.ui.tooling.preview.Preview

@Composable
fun LoginScreen(viewModel: LoginViewModel, onNavigateHome: (User) -> Unit) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val currentOnNavigateHome by rememberUpdatedState(onNavigateHome)
    LaunchedEffect(viewModel) {
        viewModel.effects.collect { effect ->
            when (effect) {
                is LoginEffect.NavigateHome -> currentOnNavigateHome(effect.user)
            }
        }
    }
    LoginContent(state = state, onIntent = viewModel::onIntent)
}

@Composable
fun LoginContent(state: LoginState, onIntent: (LoginIntent) -> Unit) {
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
            onValueChange = { onIntent(LoginIntent.EmailChanged(it)) },
            placeholder = "Email",
            testTag = "login.email",
            error = state.emailError,
            keyboardType = KeyboardType.Email,
        )
        AppTextField(
            value = state.password,
            onValueChange = { onIntent(LoginIntent.PasswordChanged(it)) },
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
            onClick = { onIntent(LoginIntent.Submit) },
            isLoading = state.isLoading,
            modifier = Modifier.testTag("login.submit"),
        )
    }
}

@Preview
@Composable
private fun LoginContentPreview() {
    AppTheme {
        LoginContent(LoginState(emailError = "Please enter your email"), onIntent = {})
    }
}
```

```kotlin
// File: features/home/contract/HomeContract.kt
package com.example.demo.features.home.contract

data class HomeState(
    val greeting: String,
    val isTransferSheetVisible: Boolean = false,
)

sealed interface HomeIntent {
    data object TransferClicked : HomeIntent
    data object TransferDismissed : HomeIntent
}

/** Home has no one-shot effects yet; add them here (e.g. navigate to a transfer flow). */
sealed interface HomeEffect
```

```kotlin
// File: features/home/viewmodel/HomeViewModel.kt
package com.example.demo.features.home.viewmodel

import com.example.demo.core.mvi.MviViewModel
import com.example.demo.core.network.services.User
import com.example.demo.features.home.contract.HomeEffect
import com.example.demo.features.home.contract.HomeIntent
import com.example.demo.features.home.contract.HomeState

class HomeViewModel(user: User) :
    MviViewModel<HomeState, HomeIntent, HomeEffect>(HomeState(greeting = "Hi, ${user.firstName}")) {

    override fun onIntent(intent: HomeIntent) {
        when (intent) {
            HomeIntent.TransferClicked -> setState { it.copy(isTransferSheetVisible = true) }
            HomeIntent.TransferDismissed -> setState { it.copy(isTransferSheetVisible = false) }
        }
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
import com.example.demo.features.home.contract.HomeIntent
import com.example.demo.features.home.contract.HomeState
import com.example.demo.features.home.viewmodel.HomeViewModel

@Composable
fun HomeScreen(viewModel: HomeViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    HomeContent(state = state, onIntent = viewModel::onIntent)
}

@Composable
fun HomeContent(state: HomeState, onIntent: (HomeIntent) -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AppTheme.colors.background)
            .safeDrawingPadding()
            .padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.m),
    ) {
        Text(
            state.greeting,
            style = AppTheme.typography.title1,
            color = AppTheme.colors.textPrimary,
            modifier = Modifier.testTag("home.greeting"),
        )
        PrimaryButton(
            text = "Transfer",
            onClick = { onIntent(HomeIntent.TransferClicked) },
            modifier = Modifier.testTag("home.transfer"),
        )
    }
    if (state.isTransferSheetVisible) {
        TransferSheet(onDismiss = { onIntent(HomeIntent.TransferDismissed) })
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
// File: commonTest:features/login/LoginReducerTest.kt
package com.example.demo.features.login

import com.example.demo.features.login.contract.LoginReducer
import com.example.demo.features.login.contract.LoginResult
import com.example.demo.features.login.contract.LoginState
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull

class LoginReducerTest {
    @Test
    fun failureStopsLoadingShowsMessageAndClearsPassword() {
        val loading = LoginState(email = "priya@example.com", password = "wrongpass1", isLoading = true)

        val next = LoginReducer.reduce(loading, LoginResult.Failed("Email or password is incorrect"))

        assertFalse(next.isLoading)
        assertEquals("Email or password is incorrect", next.formError)
        assertEquals("", next.password)
        assertEquals("priya@example.com", next.email)
    }

    @Test
    fun validationClearsAnOldFormError() {
        val next = LoginReducer.reduce(LoginState(formError = "old"), LoginResult.Validated("Please enter your email", null))
        assertEquals("Please enter your email", next.emailError)
        assertNull(next.formError)
    }
}
```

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
import com.example.demo.features.login.contract.LoginEffect
import com.example.demo.features.login.contract.LoginIntent
import com.example.demo.features.login.viewmodel.LoginViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import kotlin.test.AfterTest
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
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
        sut.onIntent(LoginIntent.PasswordChanged("password123"))

        sut.onIntent(LoginIntent.Submit)
        advanceUntilIdle()

        assertEquals("Please enter your email", sut.state.value.emailError)
        assertTrue(service.calls.isEmpty())
    }

    // US-01 AC1: valid credentials emit NavigateHome once
    @Test
    fun submitWithValidCredentialsEmitsNavigateHome() = runTest {
        val sut = LoginViewModel(FakeAuthService(Result.success(priya)))
        sut.onIntent(LoginIntent.EmailChanged("priya@example.com"))
        sut.onIntent(LoginIntent.PasswordChanged("password123"))

        sut.onIntent(LoginIntent.Submit)
        advanceUntilIdle()

        assertEquals(LoginEffect.NavigateHome(priya), sut.effects.first())
    }

    // US-01 AC3: wrong credentials show the server message
    @Test
    fun submitWithWrongCredentialsShowsServerMessage() = runTest {
        val sut = LoginViewModel(FakeAuthService(Result.failure(ApiException.Http(401, "Email or password is incorrect"))))
        sut.onIntent(LoginIntent.EmailChanged("priya@example.com"))
        sut.onIntent(LoginIntent.PasswordChanged("wrongpass1"))

        sut.onIntent(LoginIntent.Submit)
        advanceUntilIdle()

        assertEquals("Email or password is incorrect", sut.state.value.formError)
        assertEquals("", sut.state.value.password)
    }
}
```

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
        setContent { AppTheme(ThemeMode.LIGHT) { LoginScreen(viewModel = viewModel, onNavigateHome = {}) } }

        onNodeWithTag("login.submit").performClick()

        onNodeWithTag("login.email.error").assertTextEquals("Please enter your email")
    }

    // US-01 AC1
    @Test
    fun validLoginNavigatesHome() = runComposeUiTest {
        var navigatedWith: User? = null
        val viewModel = LoginViewModel(StubAuthService(Result.success(priya)))
        setContent { AppTheme(ThemeMode.LIGHT) { LoginScreen(viewModel = viewModel, onNavigateHome = { navigatedWith = it }) } }

        onNodeWithTag("login.email").performTextInput("priya@example.com")
        onNodeWithTag("login.password").performTextInput("password123")
        onNodeWithTag("login.submit").performClick()

        waitUntil(timeoutMillis = 5_000) { navigatedWith != null }
        assertEquals("Priya", navigatedWith?.firstName)
    }
}
```

## Common mistakes

- Navigation as state (`val navigateHome: Boolean`). It fires again after recomposition or when you
  come back. Use an `Effect`.
- Collecting effects with `collectAsState`. Effects are collected once in `LaunchedEffect(viewModel)`,
  and a long-running action (toast) is `launch`ed so it doesn't block the next effect.
- Logic in the reducer that needs time, I/O or randomness. Keep the reducer pure and do the work in the view model.
- One giant `AppState` for every screen. Keep one contract per screen and share data through services.
- `MutableSharedFlow(replay = 0)` for effects. Effects sent before the screen collects are lost,
  so use the buffered `Channel` in `MviViewModel`.
