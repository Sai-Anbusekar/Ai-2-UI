# MVI (Jetpack Compose)

> Templates written without a build; verified on first project build (v2.0.0).

Read `shared-foundation.md` first. Paths are relative to `app/src/main/java/com/example/demo/`.
MVI reuses everything from MVVM except the presentation layer: the services
(`core/network/services/AuthService.kt`), `app/AppContainer.kt`, `navigation/Routes.kt`,
`feature/home/TransferSheet.kt` and the `MockDataContractTest` are **identical to `mvvm.md`**.

```
com/example/demo/
├── MainActivity.kt, MainApplication.kt
├── app/                  AppContainer.kt, AppRoot.kt, LaunchOptions.kt
├── navigation/           Routes.kt, AppNavHost.kt
├── core/mvi/             MviViewModel.kt
├── core/network/, core/network/services/, core/storage/, core/util/
├── designsystem/         theme/, components/
└── feature/<feature>/    <Screen>Contract.kt (State, Intent, Result, Effect), <Screen>Reducer.kt,
                          <Screen>ViewModel.kt, <Screen>Screen.kt
```

## Rules

- **Contract** per screen: `State` (immutable data class, the single source of truth for the UI),
  `Intent` (everything the user does), `Result` (internal outcomes of side effects, never sent by
  the UI), `Effect` (one-off: navigate, toast).
- **Reducer**: a pure `object` with `reduce(state, intent)` and `reduce(state, result)`. No
  coroutines, no services, no Android. All validation and state transitions live here, so most
  tests are plain function calls.
- **ViewModel**: extends `MviViewModel<S, I, E>`. `onIntent(intent)` is the only public input. It
  runs the reducer, then starts side effects (service calls) based on the transition, feeds their
  `Result` back through the reducer and emits `Effect`s.
- **Screen**: renders `state`, sends `Intent`s, collects `effects` in a `LaunchedEffect`. The
  stateless `<Screen>Content(state, onIntent)` holds the test tags and previews.
- **Navigation, DI, sheets**: as in MVVM (`AppNavHost` maps effects to `navController.navigate`
  through lambdas).
- **Unit-test seams**: reducers (pure), view models (intent → effect, with fake services).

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

abstract class MviViewModel<S, I, E>(initialState: S) : ViewModel() {
    private val _state = MutableStateFlow(initialState)
    val state: StateFlow<S> = _state.asStateFlow()

    private val _effects = Channel<E>(Channel.BUFFERED)
    val effects: Flow<E> = _effects.receiveAsFlow()

    fun onIntent(intent: I) = handleIntent(intent)

    protected abstract fun handleIntent(intent: I)

    protected val currentState: S get() = _state.value

    protected fun setState(newState: S) {
        _state.value = newState
    }

    protected fun sendEffect(effect: E) {
        _effects.trySend(effect)
    }
}
```

```kotlin
// File: feature/login/LoginContract.kt
package com.example.demo.feature.login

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
    data object SubmitClicked : LoginIntent
}

/** Outcomes of side effects. Internal: the UI never sends these. */
sealed interface LoginResult {
    data class Succeeded(val user: User) : LoginResult
    data class Failed(val message: String) : LoginResult
}

sealed interface LoginEffect {
    data class NavigateToHome(val user: User) : LoginEffect
}
```

```kotlin
// File: feature/login/LoginReducer.kt
package com.example.demo.feature.login

import com.example.demo.core.util.Validators

/** Pure state transitions. `isLoading` turning true is the signal to start the login call. */
object LoginReducer {
    fun reduce(state: LoginState, intent: LoginIntent): LoginState = when (intent) {
        is LoginIntent.EmailChanged -> state.copy(email = intent.value)
        is LoginIntent.PasswordChanged -> state.copy(password = intent.value)
        LoginIntent.SubmitClicked -> {
            if (state.isLoading) {
                state
            } else {
                val emailError = Validators.email(state.email)
                val passwordError = Validators.password(state.password)
                state.copy(
                    emailError = emailError,
                    passwordError = passwordError,
                    formError = null,
                    isLoading = emailError == null && passwordError == null,
                )
            }
        }
    }

    fun reduce(state: LoginState, result: LoginResult): LoginState = when (result) {
        is LoginResult.Succeeded -> state.copy(isLoading = false)
        is LoginResult.Failed -> state.copy(isLoading = false, formError = result.message, password = "")
    }
}
```

```kotlin
// File: feature/login/LoginViewModel.kt
package com.example.demo.feature.login

import androidx.lifecycle.viewModelScope
import com.example.demo.core.mvi.MviViewModel
import com.example.demo.core.network.ApiError
import com.example.demo.core.network.services.AuthService
import kotlinx.coroutines.launch

class LoginViewModel(
    private val authService: AuthService,
) : MviViewModel<LoginState, LoginIntent, LoginEffect>(LoginState()) {

    override fun handleIntent(intent: LoginIntent) {
        val before = currentState
        val after = LoginReducer.reduce(before, intent)
        setState(after)
        if (intent is LoginIntent.SubmitClicked && !before.isLoading && after.isLoading) {
            login(after.email.trim(), after.password)
        }
    }

    private fun login(email: String, password: String) {
        viewModelScope.launch {
            val result = try {
                LoginResult.Succeeded(authService.login(email, password))
            } catch (e: ApiError) {
                LoginResult.Failed(e.userMessage)
            }
            setState(LoginReducer.reduce(currentState, result))
            if (result is LoginResult.Succeeded) sendEffect(LoginEffect.NavigateToHome(result.user))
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
fun LoginScreen(viewModel: LoginViewModel, onNavigateToHome: (User) -> Unit) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val navigate by rememberUpdatedState(onNavigateToHome)
    LaunchedEffect(viewModel) {
        viewModel.effects.collect { effect ->
            when (effect) {
                is LoginEffect.NavigateToHome -> navigate(effect.user)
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
            .safeDrawingPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.l),
    ) {
        Text("Welcome back", style = AppTextStyles.title1, color = colors.textPrimary,
            modifier = Modifier.testTag("login.title"))
        AppTextField(
            value = state.email, onValueChange = { onIntent(LoginIntent.EmailChanged(it)) },
            placeholder = "Email", testTag = "login.email", error = state.emailError,
            keyboardType = KeyboardType.Email,
        )
        AppTextField(
            value = state.password, onValueChange = { onIntent(LoginIntent.PasswordChanged(it)) },
            placeholder = "Password", testTag = "login.password", error = state.passwordError,
            isSecure = true, imeAction = ImeAction.Done,
            keyboardActions = KeyboardActions(onDone = { onIntent(LoginIntent.SubmitClicked) }),
        )
        state.formError?.let {
            Text(it, style = AppTextStyles.caption, color = colors.error, modifier = Modifier.testTag("login.formError"))
        }
        PrimaryButton(
            text = "Log in", onClick = { onIntent(LoginIntent.SubmitClicked) }, isLoading = state.isLoading,
            modifier = Modifier.testTag("login.submit"),
        )
    }
}

@Preview(widthDp = 393, heightDp = 852)
@Composable
private fun LoginContentPreview() {
    AppTheme { LoginContent(LoginState(formError = "Email or password is incorrect"), onIntent = {}) }
}
```

Home is simple enough to need no intents beyond the Transfer tap; keep the same contract shape so
every screen looks alike:

```kotlin
// File: feature/home/HomeContract.kt
package com.example.demo.feature.home

data class HomeState(val greeting: String)

sealed interface HomeIntent {
    data object TransferClicked : HomeIntent
}

sealed interface HomeEffect {
    data object OpenTransferSheet : HomeEffect
}
```

```kotlin
// File: feature/home/HomeViewModel.kt
package com.example.demo.feature.home

import com.example.demo.core.mvi.MviViewModel
import com.example.demo.core.network.services.User

class HomeViewModel(user: User) : MviViewModel<HomeState, HomeIntent, HomeEffect>(
    HomeState(greeting = "Hi, ${user.firstName}"),
) {
    override fun handleIntent(intent: HomeIntent) {
        when (intent) {
            HomeIntent.TransferClicked -> sendEffect(HomeEffect.OpenTransferSheet)
        }
    }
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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTextStyles
import com.example.demo.designsystem.theme.AppTheme

@Composable
fun HomeScreen(viewModel: HomeViewModel, onOpenTransfer: () -> Unit) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val open by rememberUpdatedState(onOpenTransfer)
    LaunchedEffect(viewModel) {
        viewModel.effects.collect { effect ->
            when (effect) {
                HomeEffect.OpenTransferSheet -> open()
            }
        }
    }
    HomeContent(state, viewModel::onIntent)
}

@Composable
fun HomeContent(state: HomeState, onIntent: (HomeIntent) -> Unit) {
    val colors = AppTheme.colors
    Column(
        modifier = Modifier.fillMaxSize().background(colors.background).safeDrawingPadding().padding(AppSpacing.l),
        verticalArrangement = Arrangement.spacedBy(AppSpacing.m),
    ) {
        Text(state.greeting, style = AppTextStyles.title1, color = colors.textPrimary,
            modifier = Modifier.testTag("home.greeting"))
        PrimaryButton("Transfer", onClick = { onIntent(HomeIntent.TransferClicked) },
            modifier = Modifier.testTag("home.transfer"))
    }
}

@Preview(widthDp = 393, heightDp = 852)
@Composable
private fun HomeContentPreview() {
    AppTheme { HomeContent(HomeState("Hi, Priya"), onIntent = {}) }
}
```

`AppNavHost` is the MVVM one with two changed destinations:

```kotlin
// File: navigation/AppNavHost.kt  (only the NavHost block differs from mvvm.md)
        composable<LoginRoute> {
            val viewModel = viewModel { LoginViewModel(container.authService) }
            LoginScreen(
                viewModel = viewModel,
                onNavigateToHome = { user ->
                    navController.navigate(HomeRoute(user.id, user.firstName)) {
                        popUpTo<LoginRoute> { inclusive = true }
                    }
                },
            )
        }
        composable<HomeRoute> { entry ->
            val route = entry.toRoute<HomeRoute>()
            val viewModel = viewModel { HomeViewModel(User(route.userId, route.firstName)) }
            HomeScreen(viewModel = viewModel, onOpenTransfer = { sheet = AppSheet.Transfer })
        }
```

## Tests

```kotlin
// File: app/src/test/java/com/example/demo/feature/login/LoginReducerTest.kt
package com.example.demo.feature.login

import com.example.demo.core.network.services.User
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LoginReducerTest {
    // US-01 AC2
    @Test
    fun submitWithEmptyEmailSetsErrorAndDoesNotStartLoading() {
        val state = LoginReducer.reduce(LoginState(password = "password123"), LoginIntent.SubmitClicked)
        assertEquals("Please enter your email", state.emailError)
        assertFalse(state.isLoading)
    }

    @Test
    fun validSubmitStartsLoadingAndIgnoresRepeatedTaps() {
        val loading = LoginReducer.reduce(LoginState("priya@example.com", "password123"), LoginIntent.SubmitClicked)
        assertTrue(loading.isLoading)
        assertEquals(loading, LoginReducer.reduce(loading, LoginIntent.SubmitClicked))
    }

    // US-01 AC3
    @Test
    fun failureShowsMessageAndClearsPassword() {
        val state = LoginReducer.reduce(
            LoginState("priya@example.com", "wrongpass1", isLoading = true),
            LoginResult.Failed("Email or password is incorrect"),
        )
        assertEquals("Email or password is incorrect", state.formError)
        assertEquals("", state.password)
        assertFalse(state.isLoading)
    }

    @Test
    fun successStopsLoading() {
        val state = LoginReducer.reduce(LoginState(isLoading = true), LoginResult.Succeeded(User("u_1", "Priya")))
        assertFalse(state.isLoading)
    }
}
```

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

    private val priya = User("u_1", "Priya")

    // US-01 AC1
    @Test
    fun validLoginEmitsNavigateToHome() = runTest {
        val service = FakeAuthService(Result.success(priya))
        val sut = LoginViewModel(service)
        sut.onIntent(LoginIntent.EmailChanged("priya@example.com"))
        sut.onIntent(LoginIntent.PasswordChanged("password123"))

        sut.effects.test {
            sut.onIntent(LoginIntent.SubmitClicked)
            assertEquals(LoginEffect.NavigateToHome(priya), awaitItem())
        }
        assertEquals(listOf("priya@example.com" to "password123"), service.calls)
    }

    // US-01 AC2
    @Test
    fun invalidFormNeverCallsService() = runTest {
        val service = FakeAuthService(Result.success(priya))
        val sut = LoginViewModel(service)
        sut.onIntent(LoginIntent.SubmitClicked)
        assertTrue(service.calls.isEmpty())
        assertEquals("Please enter your email", sut.state.value.emailError)
    }

    // US-01 AC3
    @Test
    fun serverErrorEndsInFormError() = runTest {
        val sut = LoginViewModel(FakeAuthService(Result.failure(ApiError.Http(401, "Email or password is incorrect"))))
        sut.onIntent(LoginIntent.EmailChanged("priya@example.com"))
        sut.onIntent(LoginIntent.PasswordChanged("wrongpass1"))
        sut.onIntent(LoginIntent.SubmitClicked)
        assertEquals("Email or password is incorrect", sut.state.value.formError)
    }
}
```

The Compose UI test is the same file as in `mvvm.md` (`LoginFlowTest`): MVI changes nothing the
user sees, and the test tags are identical.

## Common mistakes

- Side effects inside the reducer (calling a service, launching a coroutine, reading time). Keep
  it pure; start effects in `handleIntent` from the state transition.
- Intents that carry results ("LoginSucceeded" sent by the UI). Results are internal.
- Effects modelled as state (`navigateTo: User?` that must be reset) *and* as effects. Pick effects
  for one-offs; keep state for what is on screen.
- One reducer function with a giant `when` over unrelated screens. One contract per screen.
- `MutableStateFlow` mutated outside `setState`, or state copied from a stale `before` after a
  suspension: always reduce from `currentState` when a result arrives.
