# MVVM-C (MVVM + Coordinators, SwiftUI)

```
<App>/
├── App/                 <App>App.swift, AppDependencies.swift, LaunchOptions.swift
├── Coordinators/        AppCoordinator.swift, Route.swift, CoordinatorRootView.swift
├── Core/ DesignSystem/ Resources/          (same as MVVM)
└── Features/<Feature>/  Views/, ViewModels/, Models/, Coordinator/<Feature>Coordinator.swift
```

## Rules

- **Coordinators own navigation.** `AppCoordinator` (`@MainActor @Observable`) holds the navigation
  path and presented sheets, and is the only object that changes them.
- **Feature coordinators** are small `@MainActor` structs that build their feature's views and view
  models and turn view-model outcomes into coordinator calls (`onLoggedIn: { navigator.showHome($0) }`).
- **View models know nothing about navigation.** They expose closures or outcomes
  (`onLoggedIn: (User) -> Void`), injected by the feature coordinator. Unit tests assert that the
  closure was called.
- **Views never push or present.** They call view-model intents. A view-model closure performs the move.
- Services, networking, design system and `AppDependencies` are the same as MVVM. Reuse
  `Core/Network/Services/AuthService.swift` from `mvvm.md` unchanged.

## Example: Login → Home

```swift
// File: Coordinators/Route.swift
import Foundation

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
// File: Coordinators/AppCoordinator.swift
import SwiftUI
import Observation

@MainActor @Observable
final class AppCoordinator {
    var path: [Route] = []
    var sheet: Sheet?
    @ObservationIgnored let dependencies: AppDependencies

    init(dependencies: AppDependencies) {
        self.dependencies = dependencies
    }

    // MARK: Navigation API used by feature coordinators
    func showHome(_ user: User) { path.append(.home(user)) }
    func showTransfer() { sheet = .transfer }
    func dismissSheet() { sheet = nil }
    func logout() { path.removeAll() }

    // MARK: View factories
    @ViewBuilder func rootView() -> some View {
        LoginCoordinator(dependencies: dependencies, navigator: self).start()
    }

    @ViewBuilder func view(for route: Route) -> some View {
        switch route {
        case .home(let user): HomeCoordinator(user: user, navigator: self).start()
        }
    }

    @ViewBuilder func view(for sheet: Sheet) -> some View {
        switch sheet {
        case .transfer: Text("Transfer")   // replace with TransferCoordinator(...).start()
        }
    }

    func applyStartRoute() {
        #if DEBUG
        if let value = LaunchOptions.startRoute, let route = Route(launchValue: value) { path.append(route) }
        #endif
    }
}
```

```swift
// File: Coordinators/CoordinatorRootView.swift
import SwiftUI

struct CoordinatorRootView: View {
    @State private var coordinator: AppCoordinator

    init(dependencies: AppDependencies) {
        _coordinator = State(initialValue: AppCoordinator(dependencies: dependencies))
    }

    var body: some View {
        NavigationStack(path: $coordinator.path) {
            coordinator.rootView()
                .navigationDestination(for: Route.self) { coordinator.view(for: $0) }
        }
        .sheet(item: $coordinator.sheet) { coordinator.view(for: $0) }
        .task { coordinator.applyStartRoute() }
    }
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
// File: App/AppEntry.swift
import SwiftUI

@main
struct DemoApp: App {
    @State private var dependencies = AppDependencies()

    init() {
        FontRegistrar.registerAll()
    }

    var body: some Scene {
        WindowGroup {
            CoordinatorRootView(dependencies: dependencies)
        }
    }
}
```

```swift
// File: Features/Login/Coordinator/LoginCoordinator.swift
import SwiftUI

@MainActor
struct LoginCoordinator {
    let dependencies: AppDependencies
    let navigator: AppCoordinator

    func start() -> some View {
        let navigator = self.navigator
        return LoginView(viewModel: LoginViewModel(
            authService: dependencies.authService,
            onLoggedIn: { user in navigator.showHome(user) }
        ))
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

    @ObservationIgnored private let authService: AuthService
    @ObservationIgnored private let onLoggedIn: (User) -> Void

    init(authService: AuthService, onLoggedIn: @escaping (User) -> Void) {
        self.authService = authService
        self.onLoggedIn = onLoggedIn
    }

    func submit() async {
        emailError = Validators.email(email)
        passwordError = Validators.password(password)
        formError = nil
        guard emailError == nil, passwordError == nil else { return }

        isLoading = true
        defer { isLoading = false }
        do {
            let user = try await authService.login(email: email, password: password)
            onLoggedIn(user)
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
    }
}
```

```swift
// File: Features/Home/Coordinator/HomeCoordinator.swift
import SwiftUI

@MainActor
struct HomeCoordinator {
    let user: User
    let navigator: AppCoordinator

    func start() -> some View {
        let navigator = self.navigator
        return HomeView(viewModel: HomeViewModel(user: user, onTransfer: { navigator.showTransfer() }))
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
    @ObservationIgnored private let onTransfer: () -> Void

    init(user: User, onTransfer: @escaping () -> Void) {
        self.user = user
        self.onTransfer = onTransfer
    }

    func transferTapped() { onTransfer() }
}
```

```swift
// File: Features/Home/Views/HomeView.swift
import SwiftUI

struct HomeView: View {
    @State private var viewModel: HomeViewModel

    init(viewModel: HomeViewModel) {
        _viewModel = State(initialValue: viewModel)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: AppSpacing.m) {
            Text(viewModel.greeting)
                .textStyle(AppTextStyles.title1)
                .accessibilityIdentifier("home.greeting")
            Button("Transfer") { viewModel.transferTapped() }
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

- Feature views importing `AppCoordinator`. Only coordinators know about it.
- Coordinators holding view state. They build views and route; state lives in view models.
- Several `NavigationStack`s nested in pushed screens. There is one stack per tab or flow root.
