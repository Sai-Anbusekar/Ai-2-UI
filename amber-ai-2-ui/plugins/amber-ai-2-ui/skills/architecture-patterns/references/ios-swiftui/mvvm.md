# MVVM (SwiftUI)

```
<App>/
├── App/                 <App>App.swift, RootView.swift, AppDependencies.swift, LaunchOptions.swift
├── Navigation/          Route.swift, AppRouter.swift
├── Core/Network/        Endpoint, APIClient, MockAPIClient, AppEnvironment, Services/<Area>Service.swift
├── Core/Storage/ Core/Utilities/ Core/Extensions/
├── DesignSystem/        Tokens/, Components/
├── Features/<Feature>/  Views/, ViewModels/, Models/
└── Resources/           Assets.xcassets, Fonts/, MockData/
```

## Rules

- **View**: layout and bindings only. It reads view-model state, forwards user intents
  (`Task { await viewModel.submit() }`), and pushes routes through `AppRouter` from the environment
  when view-model state says so.
- **ViewModel**: `@MainActor @Observable final class`. It owns screen state (inputs, errors, loading,
  loaded data, outcome) and calls services through protocols injected in `init`. It never imports
  SwiftUI navigation and never touches `URLSession`.
- **Model**: value types for the feature. API models and services live in `Core/Network/Services`.
- **Navigation**: one `Route` enum for the whole navigation flow, one `AppRouter` holding `[Route]`
  and the presented sheet, injected with `.environment(router)`.
- **Dependencies**: `AppDependencies` (composition root) builds the clients and services once.
  Views get services from their parent, never by reaching for singletons.
- **Unit-test seams**: view models (validation, state transitions, error mapping) with stub services.

## Example: Login → Home

```swift
// File: Core/Network/Services/AuthService.swift
import Foundation

struct User: Decodable, Hashable {
    let id: String
    let firstName: String
}

struct LoginRequest: Encodable {
    let email: String
    let password: String
}

struct LoginResponse: Decodable {
    let accessToken: String
    let user: User
}

enum AuthEndpoints {
    static func login(_ body: LoginRequest) -> Endpoint<LoginResponse> {
        Endpoint(path: "auth/login", method: .post, body: body, requiresAuth: false, mockFile: "auth_login")
    }
}

protocol AuthService {
    func login(email: String, password: String) async throws -> User
}

final class AuthAPIService: AuthService {
    private let client: APIClient
    private let tokenStore: TokenStore

    init(client: APIClient, tokenStore: TokenStore) {
        self.client = client
        self.tokenStore = tokenStore
    }

    func login(email: String, password: String) async throws -> User {
        let response = try await client.send(AuthEndpoints.login(LoginRequest(email: email, password: password)))
        tokenStore.accessToken = response.accessToken
        return response.user
    }
}
```

```swift
// File: Navigation/Route.swift
import Foundation

enum Route: Hashable {
    case home(User)

    /// `-start-route <value>` for visual QA (debug builds). Uses the same sample data as the mocks.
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
    func pop() { _ = path.popLast() }
    func popToRoot() { path.removeAll() }
    func present(_ sheet: Sheet) { self.sheet = sheet }
}
```

```swift
// File: App/AppDependencies.swift
import Foundation

@MainActor
final class AppDependencies {
    let tokenStore: TokenStore
    let apiClient: APIClient
    let authService: AuthService

    init(environment: AppEnvironment = .current) {
        tokenStore = LaunchOptions.isUITesting ? InMemoryTokenStore() : KeychainTokenStore()
        apiClient = environment.makeClient(tokenStore: tokenStore)
        authService = AuthAPIService(client: apiClient, tokenStore: tokenStore)
    }
}
```

```swift
// File: App/RootView.swift
import SwiftUI

struct RootView: View {
    let dependencies: AppDependencies
    @State private var router = AppRouter()

    var body: some View {
        NavigationStack(path: $router.path) {
            LoginView(authService: dependencies.authService)
                .navigationDestination(for: Route.self) { route in
                    switch route {
                    case .home(let user): HomeView(user: user)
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

// Rename to <App>App.swift; keep exactly one @main in the target.
@main
struct DemoApp: App {
    @State private var dependencies = AppDependencies()

    init() {
        FontRegistrar.registerAll()
    }

    var body: some Scene {
        WindowGroup {
            RootView(dependencies: dependencies)
        }
    }
}
```

```swift
// File: Features/Login/ViewModels/LoginViewModel.swift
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

    private let authService: AuthService

    init(authService: AuthService) {
        self.authService = authService
    }

    func submit() async {
        emailError = Validators.email(email)
        passwordError = Validators.password(password)
        formError = nil
        guard emailError == nil, passwordError == nil else { return }

        isLoading = true
        defer { isLoading = false }
        do {
            loggedInUser = try await authService.login(email: email, password: password)
        } catch {
            formError = (error as? LocalizedError)?.errorDescription ?? "Something went wrong. Please try again."
            password = ""
        }
    }
}
```

```swift
// File: Features/Login/Views/LoginView.swift
import SwiftUI

struct LoginView: View {
    @State private var viewModel: LoginViewModel
    @Environment(AppRouter.self) private var router

    init(authService: AuthService) {
        _viewModel = State(initialValue: LoginViewModel(authService: authService))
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
// File: Features/Home/ViewModels/HomeViewModel.swift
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
// File: Features/Home/Views/HomeView.swift
import SwiftUI

struct HomeView: View {
    @State private var viewModel: HomeViewModel
    @Environment(AppRouter.self) private var router

    init(user: User) {
        _viewModel = State(initialValue: HomeViewModel(user: user))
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

- Creating the view model inside `body` (it is recreated on every render). Own it with `@State` set in `init`.
- Navigation decided inside the view model by importing the router. Expose an outcome; the view routes.
- One giant `AppViewModel`. Keep one view model per screen; share state through services.
