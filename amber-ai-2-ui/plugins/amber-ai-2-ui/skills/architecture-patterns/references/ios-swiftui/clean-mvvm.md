# Clean Architecture + MVVM (SwiftUI)

```
<App>/
├── App/            <App>App.swift, RootView.swift, LaunchOptions.swift
├── DI/             AppContainer.swift (composition root)
├── Presentation/<Feature>/  Views/, ViewModels/
├── Navigation/     Route.swift, AppRouter.swift
├── Domain/         Entities/, UseCases/, Repositories/ (protocols)
├── Data/           Repositories/ (implementations), DataSources/Remote (endpoints), DataSources/Mock,
│                   DTOs/, Mappers/
├── Core/           Network (APIClient, MockAPIClient, AppEnvironment), Storage, Utilities
├── DesignSystem/   Tokens/, Components/
└── Resources/      Assets.xcassets, Fonts/, MockData/
```

## Dependency rule

```
Presentation ──▶ Domain ◀── Data ──▶ Core/Network
```

- **Domain** is pure Swift: entities, use-case protocols and implementations, repository
  protocols. No SwiftUI, no `Codable` DTOs, no URLs.
- **Data** implements the repository protocols. DTOs mirror the API JSON exactly (from the API
  report or the proposed spec). Mappers convert DTO → Entity. The rest of the app never sees a DTO.
- **Presentation** is MVVM. View models depend on **use-case protocols** only.
- **DI/AppContainer** is the only place that knows the concrete types and wires them.
- Unit-test seams: use cases (stub repository), view models (stub use case), mappers (fixture
  JSON → entity), repositories (MockAPIClient with fixture files).

## Example: Login → Home

```swift
// File: Domain/Entities/User.swift
struct User: Hashable {
    let id: String
    let firstName: String
}
```

```swift
// File: Domain/Repositories/AuthRepository.swift
protocol AuthRepository {
    func login(email: String, password: String) async throws -> User
}
```

```swift
// File: Domain/UseCases/LoginUseCase.swift
import Foundation

protocol LoginUseCase {
    func execute(email: String, password: String) async throws -> User
}

final class DefaultLoginUseCase: LoginUseCase {
    private let repository: AuthRepository

    init(repository: AuthRepository) {
        self.repository = repository
    }

    func execute(email: String, password: String) async throws -> User {
        try await repository.login(email: email.trimmingCharacters(in: .whitespacesAndNewlines), password: password)
    }
}
```

```swift
// File: Data/DTOs/AuthDTOs.swift
struct LoginRequestDTO: Encodable {
    let email: String
    let password: String
}

struct LoginResponseDTO: Decodable {
    let accessToken: String
    let user: UserDTO
}

struct UserDTO: Decodable {
    let id: String
    let firstName: String
}
```

```swift
// File: Data/Mappers/UserMapper.swift
extension UserDTO {
    func toDomain() -> User {
        User(id: id, firstName: firstName)
    }
}
```

```swift
// File: Data/DataSources/Remote/AuthEndpoints.swift
enum AuthEndpoints {
    static func login(_ body: LoginRequestDTO) -> Endpoint<LoginResponseDTO> {
        Endpoint(path: "auth/login", method: .post, body: body, requiresAuth: false, mockFile: "auth_login")
    }
}
```

```swift
// File: Data/Repositories/DefaultAuthRepository.swift
final class DefaultAuthRepository: AuthRepository {
    private let client: APIClient
    private let tokenStore: TokenStore

    init(client: APIClient, tokenStore: TokenStore) {
        self.client = client
        self.tokenStore = tokenStore
    }

    func login(email: String, password: String) async throws -> User {
        let response = try await client.send(AuthEndpoints.login(LoginRequestDTO(email: email, password: password)))
        tokenStore.accessToken = response.accessToken
        return response.user.toDomain()
    }
}
```

```swift
// File: DI/AppContainer.swift
import Foundation

@MainActor
final class AppContainer {
    private let tokenStore: TokenStore
    private let apiClient: APIClient

    init(environment: AppEnvironment = .current) {
        tokenStore = LaunchOptions.isUITesting ? InMemoryTokenStore() : KeychainTokenStore()
        apiClient = environment.makeClient(tokenStore: tokenStore)
    }

    // Repositories
    private lazy var authRepository: AuthRepository = DefaultAuthRepository(client: apiClient, tokenStore: tokenStore)

    // Use cases
    func makeLoginUseCase() -> LoginUseCase { DefaultLoginUseCase(repository: authRepository) }

    // View models
    func makeLoginViewModel() -> LoginViewModel { LoginViewModel(loginUseCase: makeLoginUseCase()) }
    func makeHomeViewModel(user: User) -> HomeViewModel { HomeViewModel(user: user) }
}
```

```swift
// File: Navigation/Route.swift
enum Route: Hashable {
    case home(User)

    init?(launchValue: String) {
        switch launchValue {
        case "home": self = .home(User(id: "u_1", firstName: "Priya"))
        default: return nil
        }
    }
}

enum Sheet: String, Identifiable {
    case transfer
    var id: String { rawValue }
}
```

```swift
// File: Navigation/AppRouter.swift
import Observation

@MainActor @Observable
final class AppRouter {
    var path: [Route] = []
    var sheet: Sheet?

    func push(_ route: Route) { path.append(route) }
    func present(_ sheet: Sheet) { self.sheet = sheet }
    func popToRoot() { path.removeAll() }
}
```

```swift
// File: App/RootView.swift
import SwiftUI

struct RootView: View {
    let container: AppContainer
    @State private var router = AppRouter()

    var body: some View {
        NavigationStack(path: $router.path) {
            LoginView(viewModel: container.makeLoginViewModel())
                .navigationDestination(for: Route.self) { route in
                    switch route {
                    case .home(let user): HomeView(viewModel: container.makeHomeViewModel(user: user))
                    }
                }
        }
        .sheet(item: $router.sheet) { sheet in
            switch sheet {
            case .transfer: Text("Transfer")   // replace with the sheet's view
            }
        }
        .environment(router)
        .task {
            #if DEBUG
            if let value = LaunchOptions.startRoute, let route = Route(launchValue: value) { router.push(route) }
            #endif
        }
    }
}
```

```swift
// File: App/AppEntry.swift
import SwiftUI

@main
struct DemoApp: App {
    @State private var container = AppContainer()

    init() {
        FontRegistrar.registerAll()
    }

    var body: some Scene {
        WindowGroup {
            RootView(container: container)
        }
    }
}
```

```swift
// File: Presentation/Login/ViewModels/LoginViewModel.swift
import Foundation
import Observation

@MainActor @Observable
final class LoginViewModel {
    var email = ""
    var password = ""
    private(set) var emailError: String?
    private(set) var passwordError: String?
    private(set) var formError: String?
    private(set) var isLoading = false
    private(set) var loggedInUser: User?

    @ObservationIgnored private let loginUseCase: LoginUseCase

    init(loginUseCase: LoginUseCase) {
        self.loginUseCase = loginUseCase
    }

    func submit() async {
        emailError = Validators.email(email)
        passwordError = Validators.password(password)
        formError = nil
        guard emailError == nil, passwordError == nil else { return }

        isLoading = true
        defer { isLoading = false }
        do {
            loggedInUser = try await loginUseCase.execute(email: email, password: password)
        } catch {
            formError = (error as? LocalizedError)?.errorDescription ?? "Something went wrong. Please try again."
            password = ""
        }
    }
}
```

```swift
// File: Presentation/Login/Views/LoginView.swift
import SwiftUI

struct LoginView: View {
    @State private var viewModel: LoginViewModel
    @Environment(AppRouter.self) private var router

    init(viewModel: LoginViewModel) {
        _viewModel = State(initialValue: viewModel)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: AppSpacing.l) {
                Text("Welcome back").textStyle(AppTextStyles.title1)
                AppTextField(title: "Email", text: $viewModel.email, error: viewModel.emailError,
                             keyboard: .emailAddress, accessibilityID: "login.email")
                AppTextField(title: "Password", text: $viewModel.password, error: viewModel.passwordError,
                             isSecure: true, accessibilityID: "login.password")
                if let formError = viewModel.formError {
                    Text(formError)
                        .textStyle(AppTextStyles.caption, color: AppColors.error)
                        .accessibilityIdentifier("login.formError")
                }
                Button("Log in") { Task { await viewModel.submit() } }
                    .buttonStyle(PrimaryButtonStyle(isLoading: viewModel.isLoading))
                    .disabled(viewModel.isLoading)
                    .accessibilityIdentifier("login.submit")
            }
            .padding(AppSpacing.l)
        }
        .background(AppColors.background.ignoresSafeArea())
        .onChange(of: viewModel.loggedInUser) { _, user in
            if let user { router.push(.home(user)) }
        }
    }
}
```

```swift
// File: Presentation/Home/ViewModels/HomeViewModel.swift
import Observation

@MainActor @Observable
final class HomeViewModel {
    let user: User
    var greeting: String { "Hi, \(user.firstName)" }

    init(user: User) {
        self.user = user
    }
}
```

```swift
// File: Presentation/Home/Views/HomeView.swift
import SwiftUI

struct HomeView: View {
    @State private var viewModel: HomeViewModel
    @Environment(AppRouter.self) private var router

    init(viewModel: HomeViewModel) {
        _viewModel = State(initialValue: viewModel)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: AppSpacing.m) {
            Text(viewModel.greeting)
                .textStyle(AppTextStyles.title1)
                .accessibilityIdentifier("home.greeting")
            Button("Transfer") { router.present(.transfer) }
                .buttonStyle(PrimaryButtonStyle())
                .accessibilityIdentifier("home.transfer")
        }
        .padding(AppSpacing.l)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(AppColors.background.ignoresSafeArea())
        .navigationBarBackButtonHidden()
    }
}
```

## Common mistakes

- `Codable` on domain entities "to save time". DTOs and entities diverge as soon as the API changes; keep both.
- View models calling repositories directly. Go through a use case, even a thin one.
- Domain importing `Core/Network` types (`Endpoint`, `APIError`). Map errors into domain errors in
  the repository if the UI needs to tell them apart.
