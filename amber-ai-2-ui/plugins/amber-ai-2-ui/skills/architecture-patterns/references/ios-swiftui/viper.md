# VIPER (SwiftUI)

```
<App>/
├── App/                 <App>App.swift, AppDependencies.swift, LaunchOptions.swift, RootView.swift
├── Navigation/          AppNavigator.swift (shared path + sheet), Route.swift
├── Core/ DesignSystem/ Resources/          (same as MVVM)
└── Modules/<Module>/    View/, Interactor/, Presenter/, Entity/, Router/, Assembly/
```

## Rules

| Part | Responsibility | May import | Knows about |
|---|---|---|---|
| **View** | Renders the presenter's state, forwards events | SwiftUI | Presenter (concrete, observed) |
| **Presenter** | `@MainActor @Observable`. Turns events into interactor calls and router moves; formats data for display; field validation | Foundation, Observation | Interactor and Router **protocols** |
| **Interactor** | Business logic and data access through service protocols | Foundation | Services |
| **Entity** | Plain data for the module | Foundation | — |
| **Router** | Navigation for the module, via the shared `AppNavigator` | SwiftUI or Foundation | AppNavigator, other modules' Assemblies |
| **Assembly** | The only place that creates and wires View, Presenter, Interactor and Router | SwiftUI | Everything in the module + dependencies |

- Presenter-to-interactor and presenter-to-router calls go through protocols, so the presenter is
  unit-testable with spies. The interactor is unit-testable with stub services.
- Navigation destinations are built by calling the destination module's `Assembly`, never by
  constructing its view directly.
- Reuse `Core/Network/Services/AuthService.swift` from `mvvm.md` unchanged.

## Example: Login → Home

```swift
// File: Navigation/Route.swift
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
// File: Navigation/AppNavigator.swift
import Observation

@MainActor @Observable
final class AppNavigator {
    var path: [Route] = []
    var sheet: Sheet?

    func push(_ route: Route) { path.append(route) }
    func present(_ sheet: Sheet) { self.sheet = sheet }
    func popToRoot() { path.removeAll() }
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
    @State private var navigator = AppNavigator()

    var body: some View {
        NavigationStack(path: $navigator.path) {
            LoginAssembly.build(dependencies: dependencies, navigator: navigator)
                .navigationDestination(for: Route.self) { route in
                    switch route {
                    case .home(let user): HomeAssembly.build(user: user, navigator: navigator)
                    }
                }
        }
        .sheet(item: $navigator.sheet) { sheet in
            switch sheet {
            case .transfer: Text("Transfer")   // replace with TransferAssembly.build(...)
            }
        }
        .task {
            #if DEBUG
            if let value = LaunchOptions.startRoute, let route = Route(launchValue: value) { navigator.push(route) }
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
// File: Modules/Login/Entity/LoginCredentials.swift
struct LoginCredentials: Equatable {
    let email: String
    let password: String
}
```

```swift
// File: Modules/Login/Interactor/LoginInteractor.swift
import Foundation

protocol LoginInteractorInput {
    func login(_ credentials: LoginCredentials) async throws -> User
}

final class LoginInteractor: LoginInteractorInput {
    private let authService: AuthService

    init(authService: AuthService) {
        self.authService = authService
    }

    func login(_ credentials: LoginCredentials) async throws -> User {
        try await authService.login(email: credentials.email.trimmingCharacters(in: .whitespaces),
                                    password: credentials.password)
    }
}
```

```swift
// File: Modules/Login/Router/LoginRouter.swift
@MainActor
protocol LoginRouting {
    func showHome(user: User)
}

@MainActor
final class LoginRouter: LoginRouting {
    private let navigator: AppNavigator

    init(navigator: AppNavigator) {
        self.navigator = navigator
    }

    func showHome(user: User) { navigator.push(.home(user)) }
}
```

```swift
// File: Modules/Login/Presenter/LoginPresenter.swift
import Foundation
import Observation

@MainActor @Observable
final class LoginPresenter {
    var email = ""
    var password = ""
    private(set) var emailError: String?
    private(set) var passwordError: String?
    private(set) var formError: String?
    private(set) var isLoading = false

    @ObservationIgnored private let interactor: LoginInteractorInput
    @ObservationIgnored private let router: LoginRouting

    init(interactor: LoginInteractorInput, router: LoginRouting) {
        self.interactor = interactor
        self.router = router
    }

    func didTapLogin() async {
        emailError = Validators.email(email)
        passwordError = Validators.password(password)
        formError = nil
        guard emailError == nil, passwordError == nil else { return }

        isLoading = true
        defer { isLoading = false }
        do {
            let user = try await interactor.login(LoginCredentials(email: email, password: password))
            router.showHome(user: user)
        } catch {
            formError = (error as? LocalizedError)?.errorDescription ?? "Something went wrong. Please try again."
            password = ""
        }
    }
}
```

```swift
// File: Modules/Login/View/LoginView.swift
import SwiftUI

struct LoginView: View {
    @State private var presenter: LoginPresenter

    init(presenter: LoginPresenter) {
        _presenter = State(initialValue: presenter)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: AppSpacing.l) {
                Text("Welcome back").textStyle(AppTextStyles.title1)
                AppTextField(title: "Email", text: $presenter.email, error: presenter.emailError,
                             keyboard: .emailAddress, accessibilityID: "login.email")
                AppTextField(title: "Password", text: $presenter.password, error: presenter.passwordError,
                             isSecure: true, accessibilityID: "login.password")
                if let formError = presenter.formError {
                    Text(formError)
                        .textStyle(AppTextStyles.caption, color: AppColors.error)
                        .accessibilityIdentifier("login.formError")
                }
                Button("Log in") { Task { await presenter.didTapLogin() } }
                    .buttonStyle(PrimaryButtonStyle(isLoading: presenter.isLoading))
                    .disabled(presenter.isLoading)
                    .accessibilityIdentifier("login.submit")
            }
            .padding(AppSpacing.l)
        }
        .background(AppColors.background.ignoresSafeArea())
    }
}
```

```swift
// File: Modules/Login/Assembly/LoginAssembly.swift
import SwiftUI

@MainActor
enum LoginAssembly {
    static func build(dependencies: AppDependencies, navigator: AppNavigator) -> LoginView {
        let interactor = LoginInteractor(authService: dependencies.authService)
        let router = LoginRouter(navigator: navigator)
        return LoginView(presenter: LoginPresenter(interactor: interactor, router: router))
    }
}
```

```swift
// File: Modules/Home/Presenter/HomePresenter.swift
import Observation

@MainActor
protocol HomeRouting {
    func showTransfer()
}

@MainActor @Observable
final class HomePresenter {
    let greeting: String
    @ObservationIgnored private let router: HomeRouting

    init(user: User, router: HomeRouting) {
        greeting = "Hi, \(user.firstName)"
        self.router = router
    }

    func didTapTransfer() { router.showTransfer() }
}
```

```swift
// File: Modules/Home/Router/HomeRouter.swift
@MainActor
final class HomeRouter: HomeRouting {
    private let navigator: AppNavigator

    init(navigator: AppNavigator) {
        self.navigator = navigator
    }

    func showTransfer() { navigator.present(.transfer) }
}
```

```swift
// File: Modules/Home/View/HomeView.swift
import SwiftUI

struct HomeView: View {
    @State private var presenter: HomePresenter

    init(presenter: HomePresenter) {
        _presenter = State(initialValue: presenter)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: AppSpacing.m) {
            Text(presenter.greeting)
                .textStyle(AppTextStyles.title1)
                .accessibilityIdentifier("home.greeting")
            Button("Transfer") { presenter.didTapTransfer() }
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

```swift
// File: Modules/Home/Assembly/HomeAssembly.swift
import SwiftUI

@MainActor
enum HomeAssembly {
    static func build(user: User, navigator: AppNavigator) -> HomeView {
        HomeView(presenter: HomePresenter(user: user, router: HomeRouter(navigator: navigator)))
    }
}
```

A module with no business logic (like Home here) may skip the Interactor. Write that down in the
module's Assembly comment, so the omission is a recorded decision, not an oversight.

## Common mistakes

- Presenter importing SwiftUI to push views. It calls the router.
- Interactor formatting strings for display. Formatting belongs to the presenter.
- Modules constructing other modules' views. Go through the destination's Assembly.
