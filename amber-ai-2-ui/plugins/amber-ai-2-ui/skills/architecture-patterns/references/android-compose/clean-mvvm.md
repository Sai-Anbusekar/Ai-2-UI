# Clean Architecture + MVVM (Jetpack Compose)

> Templates written without a build; verified on first project build (v2.0.0).

Read `shared-foundation.md` first. Paths are relative to `app/src/main/java/com/example/demo/`.
Layers are **packages in the single `:app` module** (what `create_project.py --arch clean-mvvm`
creates). Splitting them into Gradle modules is optional and only worth it for large teams; see
"Modules" at the end.

```
com/example/demo/
├── MainActivity.kt, MainApplication.kt
├── app/                AppRoot.kt, LaunchOptions.kt
├── di/                 AppContainer.kt (composition root)
├── navigation/         Routes.kt, AppNavHost.kt
├── presentation/<feature>/   <Screen>Screen.kt, <Screen>ViewModel.kt, <Screen>UiState.kt
├── domain/             model/ (entities, DomainException), repository/ (interfaces), usecase/
├── data/               remote/ (endpoints), remote/dto/, mapper/, repository/ (implementations)
├── core/               network/ (ApiClient, MockApiClient, AppEnvironment), storage/, util/
└── designsystem/       theme/, components/
```

## Dependency rule

```
presentation ──▶ domain ◀── data ──▶ core/network
```

- **domain** is pure Kotlin: entities, repository interfaces, use cases, `DomainException`. No
  `android.*`, no Compose, no `@Serializable`, no `core.network` types.
- **data** implements repository interfaces. DTOs mirror the API JSON exactly (`@Serializable`,
  from the API report or proposed spec). Mappers convert DTO → entity. `ApiError` is mapped to
  `DomainException` here, so presentation never sees transport types.
- **presentation** is MVVM (see `mvvm.md`): view models depend on **use-case interfaces** only.
- **di/AppContainer** is the only place that knows concrete classes.
- Unit-test seams: use cases (fake repository), view models (fake use case), mappers (fixture →
  entity), repositories (`MockApiClient` + `FileMockDataSource` with the real mock files).

## Example: Login → Home

```kotlin
// File: domain/model/User.kt
package com.example.demo.domain.model

data class User(val id: String, val firstName: String)
```

```kotlin
// File: domain/model/DomainException.kt
package com.example.demo.domain.model

/** The only error type presentation catches. `userMessage` is ready to show (copy from the API/HTML). */
class DomainException(val userMessage: String, val kind: Kind = Kind.Other, cause: Throwable? = null) :
    Exception(userMessage, cause) {
    enum class Kind { SessionExpired, Network, Other }
}
```

```kotlin
// File: domain/repository/AuthRepository.kt
package com.example.demo.domain.repository

import com.example.demo.domain.model.User

interface AuthRepository {
    /** Throws DomainException. */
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
// File: data/remote/dto/AuthDtos.kt
package com.example.demo.data.remote.dto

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

import com.example.demo.core.network.ApiError
import com.example.demo.data.remote.dto.UserDto
import com.example.demo.domain.model.DomainException
import com.example.demo.domain.model.User

fun UserDto.toDomain(): User = User(id = id, firstName = firstName)

fun ApiError.toDomain(): DomainException = DomainException(
    userMessage = userMessage,
    kind = when (this) {
        ApiError.Unauthorized -> DomainException.Kind.SessionExpired
        is ApiError.Transport -> DomainException.Kind.Network
        else -> DomainException.Kind.Other
    },
    cause = this,
)
```

```kotlin
// File: data/remote/AuthEndpoints.kt
package com.example.demo.data.remote

import com.example.demo.core.network.Endpoint
import com.example.demo.core.network.HttpMethod
import com.example.demo.data.remote.dto.LoginRequestDto
import com.example.demo.data.remote.dto.LoginResponseDto

object AuthEndpoints {
    fun login(body: LoginRequestDto): Endpoint<LoginResponseDto> =
        Endpoint.send<LoginRequestDto, LoginResponseDto>(
            HttpMethod.POST, "auth/login", body, mockFile = "auth_login", requiresAuth = false,
        )
}
```

```kotlin
// File: data/repository/DefaultAuthRepository.kt
package com.example.demo.data.repository

import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.ApiError
import com.example.demo.core.storage.TokenStore
import com.example.demo.data.mapper.toDomain
import com.example.demo.data.remote.AuthEndpoints
import com.example.demo.data.remote.dto.LoginRequestDto
import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository

class DefaultAuthRepository(
    private val client: ApiClient,
    private val tokenStore: TokenStore,
) : AuthRepository {
    override suspend fun login(email: String, password: String): User {
        val response = try {
            client.send(AuthEndpoints.login(LoginRequestDto(email, password)))
        } catch (e: ApiError) {
            throw e.toDomain()
        }
        tokenStore.accessToken = response.accessToken
        return response.user.toDomain()
    }
}
```

```kotlin
// File: di/AppContainer.kt
package com.example.demo.di

import android.content.Context
import com.example.demo.app.LaunchOptions
import com.example.demo.core.network.ApiClient
import com.example.demo.core.network.AppEnvironment
import com.example.demo.core.network.makeClient
import com.example.demo.core.storage.DataStoreThemePreferences
import com.example.demo.core.storage.InMemoryThemePreferences
import com.example.demo.core.storage.InMemoryTokenStore
import com.example.demo.core.storage.KeystoreTokenStore
import com.example.demo.core.storage.ThemePreferences
import com.example.demo.core.storage.TokenStore
import com.example.demo.core.storage.settingsDataStore
import com.example.demo.data.repository.DefaultAuthRepository
import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository
import com.example.demo.domain.usecase.DefaultLoginUseCase
import com.example.demo.domain.usecase.LoginUseCase
import com.example.demo.presentation.home.HomeViewModel
import com.example.demo.presentation.login.LoginViewModel

/** Composition root. Built once per launch-options value by MainApplication. */
class AppContainer(context: Context, val launchOptions: LaunchOptions) {
    private val appContext = context.applicationContext

    private val tokenStore: TokenStore =
        if (launchOptions.isUiTesting) InMemoryTokenStore() else KeystoreTokenStore(appContext)
    val themePreferences: ThemePreferences =
        if (launchOptions.isUiTesting) InMemoryThemePreferences() else DataStoreThemePreferences(appContext.settingsDataStore)
    private val apiClient: ApiClient =
        AppEnvironment.resolve(launchOptions).makeClient(appContext, tokenStore, launchOptions.mockScenarios)

    // Repositories (one instance each)
    private val authRepository: AuthRepository by lazy { DefaultAuthRepository(apiClient, tokenStore) }

    // Use cases (cheap, new per request)
    fun loginUseCase(): LoginUseCase = DefaultLoginUseCase(authRepository)

    // View models (call inside viewModel { } so they are scoped to the back-stack entry)
    fun loginViewModel(): LoginViewModel = LoginViewModel(loginUseCase())
    fun homeViewModel(user: User): HomeViewModel = HomeViewModel(user)
}
```

`MainApplication` and `MainActivity` are as in `shared-foundation.md`, importing
`com.example.demo.di.AppContainer`; `AppRoot` takes `com.example.demo.di.AppContainer`.

```kotlin
// File: navigation/Routes.kt
package com.example.demo.navigation

import kotlinx.serialization.Serializable

@Serializable
data object LoginRoute

@Serializable
data class HomeRoute(val userId: String, val firstName: String)

enum class AppSheet { Transfer }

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
import com.example.demo.designsystem.theme.AppRadius
import com.example.demo.designsystem.theme.AppTheme
import com.example.demo.di.AppContainer
import com.example.demo.domain.model.User
import com.example.demo.presentation.home.HomeScreen
import com.example.demo.presentation.home.TransferSheet
import com.example.demo.presentation.login.LoginScreen
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppNavHost(container: AppContainer, navController: NavHostController = rememberNavController()) {
    val startDestination: Any = remember { routeForLaunchValue(container.launchOptions.startRoute) ?: LoginRoute }
    var sheet by rememberSaveable { mutableStateOf<AppSheet?>(null) }
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val closeSheet: () -> Unit = { scope.launch { sheetState.hide() }.invokeOnCompletion { sheet = null } }

    NavHost(navController = navController, startDestination = startDestination) {
        composable<LoginRoute> {
            LoginScreen(
                viewModel = viewModel { container.loginViewModel() },
                onLoggedIn = { user ->
                    navController.navigate(HomeRoute(user.id, user.firstName)) {
                        popUpTo<LoginRoute> { inclusive = true }
                    }
                },
            )
        }
        composable<HomeRoute> { entry ->
            val route = entry.toRoute<HomeRoute>()
            HomeScreen(
                viewModel = viewModel { container.homeViewModel(User(route.userId, route.firstName)) },
                onTransfer = { sheet = AppSheet.Transfer },
            )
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

```kotlin
// File: presentation/login/LoginUiState.kt
package com.example.demo.presentation.login

import com.example.demo.domain.model.User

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
// File: presentation/login/LoginViewModel.kt
package com.example.demo.presentation.login

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.demo.core.util.Validators
import com.example.demo.domain.model.DomainException
import com.example.demo.domain.usecase.LoginUseCase
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class LoginViewModel(private val loginUseCase: LoginUseCase) : ViewModel() {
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
                val user = loginUseCase(current.email, current.password)
                _uiState.update { it.copy(isLoading = false) }
                _events.send(LoginEvent.LoggedIn(user))
            } catch (e: DomainException) {
                _uiState.update { it.copy(isLoading = false, formError = e.userMessage, password = "") }
            }
        }
    }
}
```

`presentation/login/LoginScreen.kt`, `presentation/home/HomeScreen.kt`, `HomeViewModel.kt` and
`TransferSheet.kt` are the MVVM files from `mvvm.md` with two changes: the package is
`com.example.demo.presentation.<feature>`, and `User` is imported from `com.example.demo.domain.model`.
For completeness, the view model:

```kotlin
// File: presentation/home/HomeViewModel.kt
package com.example.demo.presentation.home

import androidx.lifecycle.ViewModel
import com.example.demo.domain.model.User
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

data class HomeUiState(val greeting: String)

class HomeViewModel(user: User) : ViewModel() {
    private val _uiState = MutableStateFlow(HomeUiState(greeting = "Hi, ${user.firstName}"))
    val uiState: StateFlow<HomeUiState> = _uiState.asStateFlow()
}
```

## Tests

```kotlin
// File: app/src/test/java/com/example/demo/domain/usecase/LoginUseCaseTest.kt
package com.example.demo.domain.usecase

import com.example.demo.domain.model.User
import com.example.demo.domain.repository.AuthRepository
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test

private class FakeAuthRepository(private val user: User) : AuthRepository {
    val calls = mutableListOf<Pair<String, String>>()
    override suspend fun login(email: String, password: String): User {
        calls += email to password
        return user
    }
}

class LoginUseCaseTest {
    @Test
    fun trimsEmailBeforeCallingRepository() = runTest {
        val repository = FakeAuthRepository(User("u_1", "Priya"))
        val user = DefaultLoginUseCase(repository)("  priya@example.com ", "password123")
        assertEquals("Priya", user.firstName)
        assertEquals(listOf("priya@example.com" to "password123"), repository.calls)
    }
}
```

```kotlin
// File: app/src/test/java/com/example/demo/presentation/login/LoginViewModelTest.kt
package com.example.demo.presentation.login

import app.cash.turbine.test
import com.example.demo.domain.model.DomainException
import com.example.demo.domain.model.User
import com.example.demo.domain.usecase.LoginUseCase
import com.example.demo.testutil.MainDispatcherRule
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

private class FakeLoginUseCase(var result: Result<User>) : LoginUseCase {
    var calls = 0
    override suspend fun invoke(email: String, password: String): User {
        calls++
        return result.getOrThrow()
    }
}

class LoginViewModelTest {
    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private val priya = User("u_1", "Priya")

    // US-01 AC2
    @Test
    fun emptyEmailShowsErrorAndSkipsUseCase() = runTest {
        val useCase = FakeLoginUseCase(Result.success(priya))
        val sut = LoginViewModel(useCase)
        sut.onPasswordChange("password123")
        sut.submit()
        assertEquals("Please enter your email", sut.uiState.value.emailError)
        assertTrue(useCase.calls == 0)
    }

    // US-01 AC1
    @Test
    fun validLoginEmitsLoggedIn() = runTest {
        val sut = LoginViewModel(FakeLoginUseCase(Result.success(priya)))
        sut.onEmailChange("priya@example.com")
        sut.onPasswordChange("password123")
        sut.events.test {
            sut.submit()
            assertEquals(LoginEvent.LoggedIn(priya), awaitItem())
        }
    }

    // US-01 AC3
    @Test
    fun domainErrorShowsMessageAndClearsPassword() = runTest {
        val sut = LoginViewModel(FakeLoginUseCase(Result.failure(DomainException("Email or password is incorrect"))))
        sut.onEmailChange("priya@example.com")
        sut.onPasswordChange("wrongpass1")
        sut.submit()
        assertEquals("Email or password is incorrect", sut.uiState.value.formError)
        assertEquals("", sut.uiState.value.password)
    }
}
```

```kotlin
// File: app/src/test/java/com/example/demo/data/AuthRepositoryContractTest.kt
package com.example.demo.data

import com.example.demo.core.network.FileMockDataSource
import com.example.demo.core.network.MockApiClient
import com.example.demo.core.storage.InMemoryTokenStore
import com.example.demo.data.mapper.toDomain
import com.example.demo.data.remote.dto.UserDto
import com.example.demo.data.repository.DefaultAuthRepository
import com.example.demo.domain.model.DomainException
import com.example.demo.domain.model.User
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** Repository + MockApiClient with the real mock files: DTOs, mappers and error mapping end to end. */
class AuthRepositoryContractTest {
    private val source = FileMockDataSource(File("src/main/assets/mockdata"))

    @Test
    fun mapperConvertsDto() {
        assertEquals(User("u_1", "Priya"), UserDto("u_1", "Priya").toDomain())
    }

    @Test
    fun loginMockStoresTokenAndReturnsUser() = runTest {
        val tokens = InMemoryTokenStore()
        val repository = DefaultAuthRepository(MockApiClient(source, latencyMs = 0), tokens)
        assertEquals(User("u_1", "Priya"), repository.login("a@b.co", "x"))
        assertEquals("mock-token", tokens.accessToken)
    }

    @Test
    fun invalidCredentialsScenarioBecomesDomainException() = runTest {
        val client = MockApiClient(source, latencyMs = 0, scenarios = mapOf("auth_login" to "invalid_credentials"))
        val error = runCatching { DefaultAuthRepository(client, InMemoryTokenStore()).login("a@b.co", "x") }.exceptionOrNull()
        assertEquals("Email or password is incorrect", (error as DomainException).userMessage)
        assertEquals(DomainException.Kind.Other, error.kind)
    }
}
```

The Compose UI test is `LoginFlowTest` from `mvvm.md`, unchanged (same tags, same launch extras).

## Modules (optional)

For large teams, move the packages into Gradle modules: `:core:domain` (`org.jetbrains.kotlin.jvm`
plugin, no Android), `:core:data` and `:core:network` (Android library), `:feature:<name>` (Android
library + Compose), `:app` (wires `AppContainer`). The dependency rule then fails the build instead
of relying on review. `create_project.py` writes the single-module layout; adding modules is a
Phase 3 decision recorded in `Existing_Project_Analysis.md` or the README.

## Common mistakes

- `@Serializable` on domain entities "to save time". DTOs and entities diverge as soon as the API
  changes; keep both, map in `data/mapper`.
- View models calling repositories directly. Go through a use case, even a thin one.
- Domain importing `core.network` (`Endpoint`, `ApiError`) or `android.*`. Map errors in the repository.
- Use cases holding state or coroutine scopes. They are stateless functions; the view model owns the scope.
- Creating repositories inside view-model factories each time (several token/cache instances).
  Repositories are `by lazy` singletons in `AppContainer`.
