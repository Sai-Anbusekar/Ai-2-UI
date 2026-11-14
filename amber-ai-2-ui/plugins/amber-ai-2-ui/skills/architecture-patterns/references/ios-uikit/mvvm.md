# MVVM (UIKit)

> **Status:** Templates written without a build; verified on first project build (v2.0.0).

```
<App>/
├── App/                 AppDelegate, SceneDelegate, AppDependencies, AppNavigationController,
│                        ThemeStore, LaunchOptions
├── Navigation/          Route.swift, AppRouter.swift
├── Core/Network/        Endpoint, APIClient, MockAPIClient, AppEnvironment, Services/<Area>Service.swift
├── Core/Storage/ Core/Utilities/ Core/Extensions/
├── DesignSystem/        Tokens/, Components/   (shared-foundation.md)
├── Features/<Feature>/  Views/ (<Screen>ViewController + screen-only UIViews/cells), ViewModels/, Models/
└── Resources/           Assets.xcassets, Fonts/, MockData/
```

## Rules

- **View controller** (`Views/`): builds the view hierarchy, binds to the view model, forwards user
  intents (`Task { await viewModel.submit() }`), and asks `AppRouter` to navigate when view-model
  state says so (`loggedInUser` became non-nil). No business logic, no networking, no validation.
- **ViewModel**: `@MainActor final class …: ObservableObject` with `@Published` state (inputs, errors,
  loading, loaded data, outcome). Calls services through protocols injected in `init`. Never imports
  UIKit. Unit-testable without any view.
- **Binding**: the view controller subscribes in `bind()` with `viewModel.$x.sink { [weak self] value in … }`
  and stores the subscriptions in `cancellables`. Text input flows back through `AppTextField.onTextChange`.
- **Navigation**: one `Route` enum (every screen, plus `init?(launchValue:)` for `-start-route`) and one
  `AppRouter` that owns the `UINavigationController`, builds view controllers with their view
  models and dependencies, and pushes/presents. View controllers receive the router in `init`.
- **Dependencies**: `AppDependencies` (composition root) builds clients and services once; only the
  router reads it.
- **Unit-test seams**: view models (validation, state transitions, error mapping, published
  sequences) with stub services.

## Example: Login → Home

```swift
// File: Core/Network/Services/AuthService.swift
// Identical to ../ios-swiftui/mvvm.md (no UI code).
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
// File: Navigation/Route.swift
import Foundation

enum Route {
    case home(User)

    /// `-start-route <value>` for visual QA (debug builds). Uses the same sample data as the mocks.
    init?(launchValue: String) {
        switch launchValue {
        case "home": self = .home(User(id: "u_1", firstName: "Priya"))
        default: return nil
        }
    }
}
```

```swift
// File: Navigation/AppRouter.swift
import UIKit

/// Owns the navigation stack and builds every screen with its view model.
@MainActor
final class AppRouter {
    let navigationController: UINavigationController
    private let dependencies: AppDependencies

    init(navigationController: UINavigationController, dependencies: AppDependencies) {
        self.navigationController = navigationController
        self.dependencies = dependencies
    }

    func start() {
        navigationController.setViewControllers([makeLogin()], animated: false)
        #if DEBUG
        if let value = LaunchOptions.startRoute, let route = Route(launchValue: value) {
            show(route, animated: false)
        }
        #endif
    }

    func show(_ route: Route, animated: Bool = true) {
        switch route {
        case .home(let user):
            // Login is not kept in the back stack after signing in.
            navigationController.setViewControllers([makeHome(user)], animated: animated)
        }
    }

    func showHome(_ user: User) { show(.home(user)) }

    func presentTransfer() {
        // Replace with the Transfer feature's view controller. 320 = HTML sheet height.
        navigationController.presentSheet(PlaceholderViewController(text: "Transfer", accessibilityID: "transfer.title"),
                                          height: 320)
    }

    func pop() { navigationController.popViewController(animated: true) }

    // MARK: Factories

    private func makeLogin() -> UIViewController {
        LoginViewController(viewModel: LoginViewModel(authService: dependencies.authService), router: self)
    }

    private func makeHome(_ user: User) -> UIViewController {
        HomeViewController(viewModel: HomeViewModel(user: user), router: self)
    }
}
```

```swift
// File: App/SceneDelegate.swift
import UIKit

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    private var dependencies: AppDependencies?
    private var router: AppRouter?
    private let themeStore = ThemeStore()

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        let dependencies = AppDependencies()
        let router = AppRouter(navigationController: AppNavigationController(), dependencies: dependencies)
        router.start()   // applies -start-route in DEBUG
        window.rootViewController = router.navigationController
        themeStore.attach(to: window)
        window.makeKeyAndVisible()
        self.window = window
        self.dependencies = dependencies
        self.router = router
    }
}
```

```swift
// File: Features/Login/ViewModels/LoginViewModel.swift
import Foundation
import Combine

@MainActor
final class LoginViewModel: ObservableObject {
    @Published var email = ""
    @Published var password = ""
    @Published private(set) var emailError: String?
    @Published private(set) var passwordError: String?
    @Published private(set) var formError: String?
    @Published private(set) var isLoading = false
    @Published private(set) var loggedInUser: User?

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
// File: Features/Login/Views/LoginViewController.swift
import UIKit
import Combine

final class LoginViewController: UIViewController {
    private let viewModel: LoginViewModel
    private let router: AppRouter
    private var cancellables = Set<AnyCancellable>()

    private let titleLabel = AppLabel("Welcome back", style: AppTextStyles.title1)
    private let emailField = AppTextField(placeholder: "Email", keyboard: .emailAddress, contentType: .username,
                                          returnKey: .next, accessibilityID: "login.email")
    private let passwordField = AppTextField(placeholder: "Password", isSecure: true, contentType: .password,
                                             returnKey: .go, accessibilityID: "login.password")
    private let formErrorLabel = AppLabel(style: AppTextStyles.caption, color: AppColors.error)
    private let submitButton = PrimaryButton(title: "Log in")

    init(viewModel: LoginViewModel, router: AppRouter) {
        self.viewModel = viewModel
        self.router = router
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        layout()
        bind()
    }

    private func layout() {
        view.backgroundColor = AppColors.background
        formErrorLabel.accessibilityIdentifier = "login.formError"
        formErrorLabel.isHidden = true
        submitButton.accessibilityIdentifier = "login.submit"

        let content = ScrollStackView(spacing: AppSpacing.l)
        content.install(in: view)
        content.addArrangedSubviews([titleLabel, emailField, passwordField, formErrorLabel, submitButton])
    }

    private func bind() {
        // View → view model
        emailField.onTextChange = { [weak self] text in self?.viewModel.email = text }
        passwordField.onTextChange = { [weak self] text in self?.viewModel.password = text }
        emailField.onReturn = { [weak self] in self?.passwordField.textField.becomeFirstResponder() }
        passwordField.onReturn = { [weak self] in self?.submit() }
        submitButton.addAction(UIAction { [weak self] _ in self?.submit() }, for: .touchUpInside)

        // View model → view (@Published emits the NEW value before the property changes: use it)
        viewModel.$emailError
            .sink { [weak self] message in self?.emailField.error = message }
            .store(in: &cancellables)
        viewModel.$passwordError
            .sink { [weak self] message in self?.passwordField.error = message }
            .store(in: &cancellables)
        viewModel.$password
            .sink { [weak self] value in self?.passwordField.text = value }   // cleared after a failed login
            .store(in: &cancellables)
        viewModel.$formError
            .sink { [weak self] message in
                self?.formErrorLabel.text = message
                self?.formErrorLabel.isHidden = message == nil
            }
            .store(in: &cancellables)
        viewModel.$isLoading
            .sink { [weak self] loading in
                self?.submitButton.isLoading = loading
                self?.submitButton.isEnabled = !loading
            }
            .store(in: &cancellables)
        viewModel.$loggedInUser
            .compactMap { $0 }
            .sink { [weak self] user in self?.router.showHome(user) }
            .store(in: &cancellables)
    }

    private func submit() {
        view.endEditing(true)
        Task { await viewModel.submit() }
    }
}

#Preview("Login") {
    let dependencies = AppDependencies(environment: .mock)
    let router = AppRouter(navigationController: AppNavigationController(), dependencies: dependencies)
    return LoginViewController(viewModel: LoginViewModel(authService: dependencies.authService), router: router)
}
```

```swift
// File: Features/Home/ViewModels/HomeViewModel.swift
import Foundation

@MainActor
final class HomeViewModel {
    let user: User
    var greeting: String { "Hi, \(user.firstName)" }

    init(user: User) {
        self.user = user
    }
}
```

```swift
// File: Features/Home/Views/HomeViewController.swift
import UIKit

final class HomeViewController: UIViewController {
    private let viewModel: HomeViewModel
    private let router: AppRouter

    private let greetingLabel = AppLabel(style: AppTextStyles.title1)
    private let transferButton = PrimaryButton(title: "Transfer")

    init(viewModel: HomeViewModel, router: AppRouter) {
        self.viewModel = viewModel
        self.router = router
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = AppColors.background
        greetingLabel.text = viewModel.greeting
        greetingLabel.accessibilityIdentifier = "home.greeting"
        transferButton.accessibilityIdentifier = "home.transfer"
        transferButton.addAction(UIAction { [weak self] _ in self?.router.presentTransfer() }, for: .touchUpInside)

        let stack = UIStackView(arrangedSubviews: [greetingLabel, transferButton])
        stack.axis = .vertical
        stack.spacing = AppSpacing.m
        stack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(stack)
        let guide = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: guide.topAnchor, constant: AppSpacing.l),
            stack.leadingAnchor.constraint(equalTo: guide.leadingAnchor, constant: AppSpacing.l),
            stack.trailingAnchor.constraint(equalTo: guide.trailingAnchor, constant: -AppSpacing.l),
        ])
    }
}

#Preview("Home") {
    let router = AppRouter(navigationController: AppNavigationController(),
                           dependencies: AppDependencies(environment: .mock))
    return HomeViewController(viewModel: HomeViewModel(user: User(id: "u_1", firstName: "Priya")), router: router)
}
```

## Unit test

```swift
// File: <App>Tests/Login/LoginViewModelTests.swift
import XCTest
import Combine
@testable import DemoApp

private final class StubAuthService: AuthService {
    var result: Result<User, Error>
    private(set) var calls: [(email: String, password: String)] = []
    init(result: Result<User, Error>) { self.result = result }
    func login(email: String, password: String) async throws -> User {
        calls.append((email, password))
        return try result.get()
    }
}

@MainActor
final class LoginViewModelTests: XCTestCase {
    private let priya = User(id: "u_1", firstName: "Priya")

    // US-01 AC2: empty email shows an error and does not call the API
    func testSubmitWithEmptyEmailShowsErrorAndSkipsService() async {
        let service = StubAuthService(result: .success(priya))
        let sut = LoginViewModel(authService: service)
        sut.password = "password123"

        await sut.submit()

        XCTAssertEqual(sut.emailError, "Please enter your email")
        XCTAssertTrue(service.calls.isEmpty)
        XCTAssertNil(sut.loggedInUser)
    }

    // US-01 AC1: valid credentials publish loading → done and the logged-in user
    func testSubmitWithValidCredentialsPublishesLoadingAndUser() async {
        let sut = LoginViewModel(authService: StubAuthService(result: .success(priya)))
        sut.email = "priya@example.com"
        sut.password = "password123"
        var loadingStates: [Bool] = []
        let subscription = sut.$isLoading.sink { loadingStates.append($0) }

        await sut.submit()
        subscription.cancel()

        XCTAssertEqual(loadingStates, [false, true, false])
        XCTAssertEqual(sut.loggedInUser, priya)
    }

    // US-01 AC3: wrong credentials show the server message and clear the password
    func testSubmitWithWrongCredentialsShowsServerMessage() async {
        let service = StubAuthService(result: .failure(APIError.http(status: 401, message: "Email or password is incorrect")))
        let sut = LoginViewModel(authService: service)
        sut.email = "priya@example.com"
        sut.password = "wrongpass1"

        await sut.submit()

        XCTAssertEqual(sut.formError, "Email or password is incorrect")
        XCTAssertEqual(sut.password, "")
        XCTAssertNil(sut.loggedInUser)
    }
}
```

The mock-data contract test from `skills/test-generation/SKILL.md` (`MockDataContractTests`)
works unchanged (`Bundle(for: AppDependencies.self)`).

## XCUITest

```swift
// File: <App>UITests/LoginFlowUITests.swift
import XCTest

final class LoginFlowUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    private func launch(_ extra: [String] = []) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-testing", "-use-mock-api"] + extra
        app.launch()
        return app
    }

    private func logIn(_ app: XCUIApplication, password: String) {
        let email = app.textFields["login.email"]
        XCTAssertTrue(email.waitForExistence(timeout: 10))
        email.tap()
        email.typeText("priya@example.com")
        let passwordField = app.secureTextFields["login.password"]
        passwordField.tap()
        passwordField.typeText(password)
        app.buttons["login.submit"].tap()
    }

    // US-01 AC1
    func testValidLoginShowsHomeGreeting() {
        let app = launch()
        logIn(app, password: "password123")
        let greeting = app.staticTexts["home.greeting"]
        XCTAssertTrue(greeting.waitForExistence(timeout: 10))
        XCTAssertEqual(greeting.label, "Hi, Priya")
    }

    // US-01 AC2
    func testEmptyEmailShowsValidationError() {
        let app = launch()
        let submit = app.buttons["login.submit"]
        XCTAssertTrue(submit.waitForExistence(timeout: 10))
        submit.tap()
        let error = app.staticTexts["login.email.error"]
        XCTAssertTrue(error.waitForExistence(timeout: 5))
        XCTAssertEqual(error.label, "Please enter your email")
    }

    // US-01 AC3 (mock error scenario)
    func testWrongCredentialsShowServerMessage() {
        let app = launch(["-mock-scenario", "auth_login=invalid_credentials"])
        logIn(app, password: "wrongpass1")
        let error = app.staticTexts["login.formError"]
        XCTAssertTrue(error.waitForExistence(timeout: 10))
        XCTAssertEqual(error.label, "Email or password is incorrect")
    }

    // US-02 AC1: Transfer opens as a sheet
    func testTransferOpensSheet() {
        let app = launch(["-start-route", "home"])
        let transfer = app.buttons["home.transfer"]
        XCTAssertTrue(transfer.waitForExistence(timeout: 10))
        transfer.tap()
        XCTAssertTrue(app.staticTexts["transfer.title"].waitForExistence(timeout: 5))
    }
}
```

## Common mistakes

- Reading `viewModel.someProperty` inside a `$someProperty` sink: it still has the old value (willSet).
- The view model importing UIKit or holding the router. It exposes an outcome; the view controller routes.
- Building view controllers inside other view controllers. `AppRouter` is the only factory.
- Forgetting `.store(in: &cancellables)`: the subscription is cancelled immediately and nothing updates.
- One giant `AppViewModel`. Keep one view model per screen; share state through services.
