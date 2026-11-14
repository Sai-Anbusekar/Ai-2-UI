# Clean Architecture + MVVM (Compose Multiplatform)

> Status: **Templates written without a build; verified on first project build (v2.0.0).**

```
composeApp/src/commonMain/kotlin/<pkg>/
├── App.kt                      (this file's version: uses di/AppContainer)
├── app/                        PlatformContext, LaunchOptions
├── di/                         AppContainer.kt (composition root, the only place that knows concrete types)
├── navigation/                 Routes.kt, AppNavHost.kt
├── presentation/<feature>/     ui/ (Screen, Content, sheets), viewmodel/ (ViewModel, UiState)
├── domain/                     model/ (entities), repository/ (interfaces), usecase/
├── data/                       dto/ (@Serializable, mirrors the API JSON), mapper/ (DTO → entity),
│                               remote/ (<Area>Endpoints), repository/ (implementations)
├── core/                       network (ApiClient, Ktor/Mock, AppEnvironment), storage, util
└── designsystem/               theme/, components/
```

## Dependency rule

```
presentation ──▶ domain ◀── data ──▶ core/network
```

- **domain** is pure Kotlin: no Compose, no `@Serializable`, no Ktor, no `core.network` imports.
  It holds entities, repository interfaces and use cases (an interface plus a `Default…` implementation).
- **data** implements the repository interfaces. DTOs mirror the API JSON exactly (API report or
  proposed spec). Mappers convert DTO → entity, and nothing outside `data` sees a DTO.
- **presentation** is MVVM (multiplatform `ViewModel` + `StateFlow<UiState>`). View models depend
  on **use-case interfaces** only.
- **di/AppContainer** wires everything. `AppNavHost` asks it for view models.
- Test seams: use cases (fake repository), view models (fake use case), mappers (fixture → entity),
  repositories (`MockApiClient` with in-memory fixture files). All of them run in `commonTest`.

## Example: Login → Home

```kotlin
// File: domain/model/User.kt
package com.example.demo.domain.model

data class User(val id: String, val firstName: String)
```

```kotlin
// File: domain/repository/AuthRepository.kt
package com.example.demo.domain.repository

import com.example.demo.domain.model.User

interface AuthRepository {
    suspend fun login(email: String, password: String): User
}
```

```kotlin
// File: domain/usecase/LoginUseCase.kt
package com.example.demo.domain.usecase

import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository

interface LoginUseCase {
    suspend operator fun invoke(email: String, password: String): User
}

class DefaultLoginUseCase(private val repository: AuthRepository) : LoginUseCase {
    override suspend fun invoke(email: String, password: String): User =
        repository.login(email.trim(), password)
}
```

```kotlin
// File: data/dto/AuthDtos.kt
package com.example.demo.data.dto

import kotlinx.serialization.Serializable

@Serializable
data class LoginRequestDto(val email: String, val password: String)

@Serializable
data class LoginResponseDto(val accessToken: String, val user: UserDto)

@Serializable
data class UserDto(val id: String, val firstName: String)
```

```kotlin
// File: data/mapper/UserMapper.kt
package com.example.demo.data.mapper

import com.example.demo.data.dto.UserDto
import com.example.demo.domain.model.User

fun UserDto.toDomain(): User = User(id = id, firstName = firstName)
```

```kotlin
// File: data/remote/AuthEndpoints.kt
package com.example.demo.data.remote

import com.example.demo.core.network.Endpoint
import com.example.demo.core.network.HttpMethod
import com.example.demo.core.network.jsonBody
import com.example.demo.data.dto.LoginRequestDto
import com.example.demo.data.dto.LoginResponseDto

object AuthEndpoints {
    fun login(body: LoginRequestDto) = Endpoint(
        path = "auth/login",
        responseSerializer = LoginResponseDto.serializer(),
        mockFile = "auth_login",
        method = HttpMethod.POST,
        body = jsonBody(body),
        requiresAuth = false,
    )
}
```

```kotlin
// File: data/repository/DefaultAuthRepository.kt
package com.example.demo.data.repository

import com.example.demo.core.network.ApiClient
import com.example.demo.core.storage.TokenStore
import com.example.demo.data.dto.LoginRequestDto
import com.example.demo.data.mapper.toDomain
import com.example.demo.data.remote.AuthEndpoints
import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository

class DefaultAuthRepository(
    private val client: ApiClient,
    private val tokenStore: TokenStore,
) : AuthRepository {
    override suspend fun login(email: String, password: String): User {
        val response = client.send(AuthEndpoints.login(LoginRequestDto(email, password)))
        tokenStore.accessToken = response.accessToken
        return response.user.toDomain()
    }
}
```

```kotlin
// File: di/AppContainer.kt
package com.example.demo.di

import com.example.demo.app.LaunchOptions
import com.example.demo.app.PlatformContext
import com.example.demo.app.readLaunchOptions
import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.AppEnvironment
import com.example.demo.core.network.makeClient
import com.example.demo.core.storage.InMemoryTokenStore
import com.example.demo.core.storage.ThemePreferences
import com.example.demo.core.storage.TokenStore
import com.example.demo.core.storage.createSecureTokenStore
import com.example.demo.data.repository.DefaultAuthRepository
import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository
import com.example.demo.domain.usecase.DefaultLoginUseCase
import com.example.demo.domain.usecase.LoginUseCase
import com.example.demo.presentation.home.viewmodel.HomeViewModel
import com.example.demo.presentation.login.viewmodel.LoginViewModel
import com.russhwolf.settings.Settings

/** Composition root: built once in App(). */
class AppContainer(context: PlatformContext) {
    val launchOptions: LaunchOptions = readLaunchOptions(context)
    val themePreferences = ThemePreferences(Settings())

    private val tokenStore: TokenStore =
        if (launchOptions.isUiTesting) InMemoryTokenStore() else createSecureTokenStore(context)
    private val apiClient: ApiClient = AppEnvironment.resolve(launchOptions).makeClient(tokenStore, launchOptions)

    // Repositories
    private val authRepository: AuthRepository by lazy { DefaultAuthRepository(apiClient, tokenStore) }

    // Use cases
    fun makeLoginUseCase(): LoginUseCase = DefaultLoginUseCase(authRepository)

    // View models
    fun makeLoginViewModel(): LoginViewModel = LoginViewModel(makeLoginUseCase())
    fun makeHomeViewModel(user: User): HomeViewModel = HomeViewModel(user)
}
```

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
import com.example.demo.app.PlatformContext
import com.example.demo.designsystem.components.ToastHost
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.di.AppContainer
import com.example.demo.navigation.AppNavHost

/** Shared entry: MainActivity (Android) and MainViewController (iOS) call this. */
@Composable
fun App(context: PlatformContext) {
    val container = remember(context) { AppContainer(context) }
    val themeMode by container.themePreferences.mode.collectAsState()
    AppTheme(themeMode) {
        ToastHost {
            Box(Modifier.fillMaxSize().background(AppTheme.colors.background)) {
                AppNavHost(container)
            }
        }
    }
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
import com.example.demo.di.AppContainer
import com.example.demo.domain.model.User
import com.example.demo.presentation.home.ui.HomeScreen
import com.example.demo.presentation.login.ui.LoginScreen

@Composable
fun AppNavHost(
    container: AppContainer,
    navController: NavHostController = rememberNavController(),
) {
    val startDestination: Any = remember {
        container.launchOptions.startRoute?.let(::routeForLaunchValue) ?: LoginRoute
    }
    NavHost(navController = navController, startDestination = startDestination) {
        composable<LoginRoute> {
            val viewModel = viewModel { container.makeLoginViewModel() }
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
            val viewModel = viewModel { container.makeHomeViewModel(User(id = route.userId, firstName = route.firstName)) }
            HomeScreen(viewModel = viewModel)
        }
    }
}
```

```kotlin
// File: presentation/login/viewmodel/LoginUiState.kt
package com.example.demo.presentation.login.viewmodel

import com.example.demo.domain.model.User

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
// File: presentation/login/viewmodel/LoginViewModel.kt
package com.example.demo.presentation.login.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.demo.core.network.userMessage
import com.example.demo.core.util.Validators
import com.example.demo.domain.usecase.LoginUseCase
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class LoginViewModel(private val loginUseCase: LoginUseCase) : ViewModel() {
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
                val user = loginUseCase(current.email, current.password)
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
// File: presentation/login/ui/LoginScreen.kt
package com.example.demo.presentation.login.ui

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
import com.example.demo.designsystem.components.AppTextField
import com.example.demo.designsystem.components.PrimaryButton
import com.example.demo.designsystem.theme.AppSpacing
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.domain.model.User
import com.example.demo.presentation.login.viewmodel.LoginUiState
import com.example.demo.presentation.login.viewmodel.LoginViewModel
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
// File: presentation/home/viewmodel/HomeViewModel.kt
package com.example.demo.presentation.home.viewmodel

import androidx.lifecycle.ViewModel
import com.example.demo.domain.model.User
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
// File: presentation/home/ui/HomeScreen.kt
package com.example.demo.presentation.home.ui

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
import com.example.demo.presentation.home.viewmodel.HomeViewModel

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
// File: presentation/home/ui/TransferSheet.kt
package com.example.demo.presentation.home.ui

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
// File: commonTest:domain/usecase/LoginUseCaseTest.kt
package com.example.demo.domain.usecase

import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals

class LoginUseCaseTest {
    private class FakeAuthRepository : AuthRepository {
        val calls = mutableListOf<Pair<String, String>>()
        override suspend fun login(email: String, password: String): User {
            calls += email to password
            return User(id = "u_1", firstName = "Priya")
        }
    }

    @Test
    fun trimsTheEmailBeforeCallingTheRepository() = runTest {
        val repository = FakeAuthRepository()
        val user = DefaultLoginUseCase(repository)(" priya@example.com ", "password123")
        assertEquals(listOf("priya@example.com" to "password123"), repository.calls)
        assertEquals("Priya", user.firstName)
    }
}
```

```kotlin
// File: commonTest:data/repository/DefaultAuthRepositoryTest.kt
package com.example.demo.data.repository

import com.example.demo.core.network.ApiException
import com.example.demo.core.network.MockApiClient
import com.example.demo.core.storage.InMemoryTokenStore
import com.example.demo.domain.model.User
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.time.Duration

/** Repository + MockApiClient + mapper, with fixtures identical to composeResources/files/mockdata. */
class DefaultAuthRepositoryTest {
    private val fixtures = mapOf(
        "auth_login" to """{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }""",
        "auth_login__invalid_credentials" to
            """{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }""",
    )

    private fun client(scenarios: Map<String, String> = emptyMap()) =
        MockApiClient(scenarios = scenarios, latency = Duration.ZERO, loadFile = { fixtures[it] })

    @Test
    fun loginStoresTheTokenAndMapsTheUser() = runTest {
        val tokens = InMemoryTokenStore()
        val user = DefaultAuthRepository(client(), tokens).login("priya@example.com", "password123")
        assertEquals(User(id = "u_1", firstName = "Priya"), user)
        assertEquals("mock-token", tokens.accessToken)
    }

    @Test
    fun invalidCredentialsKeepTheServerMessage() = runTest {
        val repository = DefaultAuthRepository(client(mapOf("auth_login" to "invalid_credentials")), InMemoryTokenStore())
        val error = assertFailsWith<ApiException.Http> { repository.login("priya@example.com", "wrongpass1") }
        assertEquals("Email or password is incorrect", error.message)
    }
}
```

```kotlin
// File: commonTest:presentation/login/LoginViewModelTest.kt
package com.example.demo.presentation.login

import com.example.demo.core.network.ApiException
import com.example.demo.domain.model.User
import com.example.demo.domain.usecase.LoginUseCase
import com.example.demo.presentation.login.viewmodel.LoginViewModel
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
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class LoginViewModelTest {
    private class FakeLoginUseCase(var result: Result<User>) : LoginUseCase {
        val calls = mutableListOf<Pair<String, String>>()
        override suspend fun invoke(email: String, password: String): User {
            calls += email to password
            return result.getOrThrow()
        }
    }

    private val priya = User(id = "u_1", firstName = "Priya")

    @BeforeTest
    fun setUp() = Dispatchers.setMain(StandardTestDispatcher())

    @AfterTest
    fun tearDown() = Dispatchers.resetMain()

    // US-01 AC2
    @Test
    fun submitWithEmptyEmailShowsErrorAndSkipsUseCase() = runTest {
        val useCase = FakeLoginUseCase(Result.success(priya))
        val sut = LoginViewModel(useCase)
        sut.onPasswordChange("password123")

        sut.submit()
        advanceUntilIdle()

        assertEquals("Please enter your email", sut.state.value.emailError)
        assertTrue(useCase.calls.isEmpty())
    }

    // US-01 AC1
    @Test
    fun submitWithValidCredentialsLogsIn() = runTest {
        val sut = LoginViewModel(FakeLoginUseCase(Result.success(priya)))
        sut.onEmailChange("priya@example.com")
        sut.onPasswordChange("password123")

        sut.submit()
        advanceUntilIdle()

        assertEquals(priya, sut.state.value.loggedInUser)
    }

    // US-01 AC3
    @Test
    fun submitWithWrongCredentialsShowsServerMessage() = runTest {
        val sut = LoginViewModel(FakeLoginUseCase(Result.failure(ApiException.Http(401, "Email or password is incorrect"))))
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

```kotlin
// File: iosTest:presentation/login/LoginScreenUiTest.kt
// Also: androidInstrumentedTest:presentation/login/LoginScreenUiTest.kt
package com.example.demo.presentation.login

import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.runComposeUiTest
import com.example.demo.core.network.ApiException
import com.example.demo.core.storage.ThemeMode
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.domain.model.User
import com.example.demo.domain.usecase.LoginUseCase
import com.example.demo.presentation.login.ui.LoginScreen
import com.example.demo.presentation.login.viewmodel.LoginViewModel
import kotlin.test.Test

@OptIn(ExperimentalTestApi::class)
class LoginScreenUiTest {
    private class StubLoginUseCase(private val result: Result<User>) : LoginUseCase {
        override suspend fun invoke(email: String, password: String): User = result.getOrThrow()
    }

    // US-01 AC2
    @Test
    fun emptySubmitShowsEmailError() = runComposeUiTest {
        val viewModel = LoginViewModel(StubLoginUseCase(Result.success(User("u_1", "Priya"))))
        setContent { AppTheme(ThemeMode.LIGHT) { LoginScreen(viewModel = viewModel, onLoggedIn = {}) } }

        onNodeWithTag("login.submit").performClick()

        onNodeWithTag("login.email.error").assertTextEquals("Please enter your email")
    }

    // US-01 AC3
    @Test
    fun wrongCredentialsShowServerMessage() = runComposeUiTest {
        val failure = ApiException.Http(401, "Email or password is incorrect")
        val viewModel = LoginViewModel(StubLoginUseCase(Result.failure(failure)))
        setContent { AppTheme(ThemeMode.LIGHT) { LoginScreen(viewModel = viewModel, onLoggedIn = {}) } }

        onNodeWithTag("login.email").performTextInput("priya@example.com")
        onNodeWithTag("login.password").performTextInput("wrongpass1")
        onNodeWithTag("login.submit").performClick()

        waitUntilExactlyOneExists(hasTestTag("login.formError"), timeoutMillis = 5_000)
        onNodeWithTag("login.formError").assertTextEquals("Email or password is incorrect")
    }
}
```

## Common mistakes

- `@Serializable` on domain entities "to save time". DTOs and entities drift apart as soon as the
  API changes, so keep both and map in `data/mapper`.
- View models calling repositories directly. Go through a use case, even a thin one.
- `domain` importing `core.network` (`Endpoint`, `ApiException`) or Ktor. If the UI must tell
  errors apart, map them to domain errors (`sealed class AuthError`) in the repository.
- Building concrete types outside `di/AppContainer` (for example `DefaultAuthRepository(...)` in a screen).
- Putting DTOs in routes. Routes carry IDs and small values, and the destination loads entities through a use case.
