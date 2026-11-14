# MVVM-C (MVVM + Coordinators, UIKit)

> **Status:** Templates written without a build; verified on first project build (v2.0.0).

```
<App>/
├── App/                 AppDelegate, SceneDelegate, AppDependencies, AppNavigationController,
│                        ThemeStore, LaunchOptions
├── Coordinators/        Coordinator.swift (protocol), AppCoordinator.swift, Route.swift
├── Core/ DesignSystem/ Resources/          (same as MVVM)
└── Features/<Feature>/  Views/ (<Screen>ViewController), ViewModels/, Models/,
                         Coordinator/<Feature>Coordinator.swift
```

## Rules

- **Coordinators own navigation.** A coordinator is a `@MainActor final class` conforming to
  `Coordinator`. It creates view models and view controllers, injects closures into the view
  models, and pushes/presents on the `UINavigationController` it was given.
- **AppCoordinator** is created by `SceneDelegate` with the root `AppNavigationController` and
  `AppDependencies`. It starts the first flow, applies `-start-route` (DEBUG), and switches flows
  when a child finishes (Login → Home, logout → Login).
- **Child coordinators** are retained in `childCoordinators` while their flow is alive and removed
  when they finish (`onFinish`). A coordinator nobody retains silently stops navigating.
- **View models know nothing about navigation.** They expose closures (`onLoggedIn: (User) -> Void`)
  set by their coordinator. Unit tests assert that the closure was called.
- **View controllers never push or present.** They call view-model intents only, and know neither
  the coordinator nor the router.
- Services, networking, design system and `AppDependencies` are the same as MVVM. Reuse
  `Core/Network/Services/AuthService.swift` and `App/AppDependencies.swift` from `mvvm.md` unchanged.

## Example: Login → Home

```swift
// File: Coordinators/Coordinator.swift
import UIKit

@MainActor
protocol Coordinator: AnyObject {
    var childCoordinators: [Coordinator] { get set }
    var navigationController: UINavigationController { get }
    func start()
}

extension Coordinator {
    func addChild(_ coordinator: Coordinator) {
        childCoordinators.append(coordinator)
    }

    func removeChild(_ coordinator: Coordinator) {
        childCoordinators.removeAll { $0 === coordinator }
    }
}
```

```swift
// File: Coordinators/Route.swift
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
// File: Coordinators/AppCoordinator.swift
import UIKit

@MainActor
final class AppCoordinator: Coordinator {
    var childCoordinators: [Coordinator] = []
    let navigationController: UINavigationController
    private let dependencies: AppDependencies

    init(navigationController: UINavigationController, dependencies: AppDependencies) {
        self.navigationController = navigationController
        self.dependencies = dependencies
    }

    func start() {
        #if DEBUG
        if let value = LaunchOptions.startRoute, let route = Route(launchValue: value) {
            show(route)
            return
        }
        #endif
        showLogin()
    }

    func show(_ route: Route) {
        switch route {
        case .home(let user): showHome(user)
        }
    }

    private func showLogin() {
        childCoordinators.removeAll()
        let login = LoginCoordinator(navigationController: navigationController, authService: dependencies.authService)
        login.onFinish = { [weak self, weak login] user in
            guard let self else { return }
            if let login { self.removeChild(login) }
            self.showHome(user)
        }
        addChild(login)
        login.start()
    }

    private func showHome(_ user: User) {
        let home = HomeCoordinator(navigationController: navigationController, user: user)
        home.onLogout = { [weak self] in self?.showLogin() }
        addChild(home)
        home.start()
    }
}
```

```swift
// File: App/SceneDelegate.swift
import UIKit

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    private var appCoordinator: AppCoordinator?
    private let themeStore = ThemeStore()

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        let navigationController = AppNavigationController()
        let coordinator = AppCoordinator(navigationController: navigationController, dependencies: AppDependencies())
        coordinator.start()   // applies -start-route in DEBUG
        window.rootViewController = navigationController
        themeStore.attach(to: window)
        window.makeKeyAndVisible()
        self.window = window
        appCoordinator = coordinator   // retained for the life of the scene
    }
}
```

```swift
// File: Features/Login/Coordinator/LoginCoordinator.swift
import UIKit

@MainActor
final class LoginCoordinator: Coordinator {
    var childCoordinators: [Coordinator] = []
    let navigationController: UINavigationController
    /// Set by the parent; called once the user is signed in.
    var onFinish: ((User) -> Void)?
    private let authService: AuthService

    init(navigationController: UINavigationController, authService: AuthService) {
        self.navigationController = navigationController
        self.authService = authService
    }

    func start() {
        let viewModel = LoginViewModel(authService: authService, onLoggedIn: { [weak self] user in
            self?.onFinish?(user)
        })
        navigationController.setViewControllers([LoginViewController(viewModel: viewModel)], animated: false)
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

    private let authService: AuthService
    private let onLoggedIn: (User) -> Void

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
// File: Features/Login/Views/LoginViewController.swift
import UIKit
import Combine

final class LoginViewController: UIViewController {
    private let viewModel: LoginViewModel
    private var cancellables = Set<AnyCancellable>()

    private let titleLabel = AppLabel("Welcome back", style: AppTextStyles.title1)
    private let emailField = AppTextField(placeholder: "Email", keyboard: .emailAddress, contentType: .username,
                                          returnKey: .next, accessibilityID: "login.email")
    private let passwordField = AppTextField(placeholder: "Password", isSecure: true, contentType: .password,
                                             returnKey: .go, accessibilityID: "login.password")
    private let formErrorLabel = AppLabel(style: AppTextStyles.caption, color: AppColors.error)
    private let submitButton = PrimaryButton(title: "Log in")

    init(viewModel: LoginViewModel) {
        self.viewModel = viewModel
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = AppColors.background
        formErrorLabel.accessibilityIdentifier = "login.formError"
        formErrorLabel.isHidden = true
        submitButton.accessibilityIdentifier = "login.submit"

        let content = ScrollStackView(spacing: AppSpacing.l)
        content.install(in: view)
        content.addArrangedSubviews([titleLabel, emailField, passwordField, formErrorLabel, submitButton])
        bind()
    }

    private func bind() {
        emailField.onTextChange = { [weak self] text in self?.viewModel.email = text }
        passwordField.onTextChange = { [weak self] text in self?.viewModel.password = text }
        emailField.onReturn = { [weak self] in self?.passwordField.textField.becomeFirstResponder() }
        passwordField.onReturn = { [weak self] in self?.submit() }
        submitButton.addAction(UIAction { [weak self] _ in self?.submit() }, for: .touchUpInside)

        viewModel.$emailError
            .sink { [weak self] message in self?.emailField.error = message }
            .store(in: &cancellables)
        viewModel.$passwordError
            .sink { [weak self] message in self?.passwordField.error = message }
            .store(in: &cancellables)
        viewModel.$password
            .sink { [weak self] value in self?.passwordField.text = value }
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
    }

    private func submit() {
        view.endEditing(true)
        Task { await viewModel.submit() }
    }
}

#Preview("Login") {
    let service = AuthAPIService(client: MockAPIClient(latency: .zero), tokenStore: InMemoryTokenStore())
    return LoginViewController(viewModel: LoginViewModel(authService: service, onLoggedIn: { _ in }))
}
```

```swift
// File: Features/Home/Coordinator/HomeCoordinator.swift
import UIKit

@MainActor
final class HomeCoordinator: Coordinator {
    var childCoordinators: [Coordinator] = []
    let navigationController: UINavigationController
    var onLogout: (() -> Void)?
    private let user: User

    init(navigationController: UINavigationController, user: User) {
        self.navigationController = navigationController
        self.user = user
    }

    func start() {
        let viewModel = HomeViewModel(user: user, onTransfer: { [weak self] in self?.showTransfer() })
        // Login is not kept in the back stack after signing in.
        navigationController.setViewControllers([HomeViewController(viewModel: viewModel)], animated: true)
    }

    private func showTransfer() {
        // Replace with TransferCoordinator(...).start() once the Transfer feature exists.
        navigationController.presentSheet(PlaceholderViewController(text: "Transfer", accessibilityID: "transfer.title"),
                                          height: 320)
    }
}
```

```swift
// File: Features/Home/ViewModels/HomeViewModel.swift
import Foundation

@MainActor
final class HomeViewModel {
    let user: User
    var greeting: String { "Hi, \(user.firstName)" }
    private let onTransfer: () -> Void

    init(user: User, onTransfer: @escaping () -> Void) {
        self.user = user
        self.onTransfer = onTransfer
    }

    func transferTapped() { onTransfer() }
}
```

```swift
// File: Features/Home/Views/HomeViewController.swift
import UIKit

final class HomeViewController: UIViewController {
    private let viewModel: HomeViewModel
    private let greetingLabel = AppLabel(style: AppTextStyles.title1)
    private let transferButton = PrimaryButton(title: "Transfer")

    init(viewModel: HomeViewModel) {
        self.viewModel = viewModel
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
        transferButton.addAction(UIAction { [weak self] _ in self?.viewModel.transferTapped() }, for: .touchUpInside)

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
    HomeViewController(viewModel: HomeViewModel(user: User(id: "u_1", firstName: "Priya"), onTransfer: {}))
}
```

## Unit test

```swift
// File: <App>Tests/Login/LoginViewModelTests.swift
import XCTest
@testable import DemoApp

private final class StubAuthService: AuthService {
    var result: Result<User, Error>
    private(set) var calls = 0
    init(result: Result<User, Error>) { self.result = result }
    func login(email: String, password: String) async throws -> User {
        calls += 1
        return try result.get()
    }
}

@MainActor
final class LoginViewModelTests: XCTestCase {
    private let priya = User(id: "u_1", firstName: "Priya")

    // US-01 AC1: a successful login hands the user to the coordinator
    func testSubmitWithValidCredentialsCallsOnLoggedIn() async {
        var loggedIn: [User] = []
        let sut = LoginViewModel(authService: StubAuthService(result: .success(priya)),
                                 onLoggedIn: { loggedIn.append($0) })
        sut.email = "priya@example.com"
        sut.password = "password123"

        await sut.submit()

        XCTAssertEqual(loggedIn, [priya])
        XCTAssertFalse(sut.isLoading)
    }

    // US-01 AC3: wrong credentials show the message and do not navigate
    func testSubmitWithWrongCredentialsDoesNotNavigate() async {
        var loggedIn: [User] = []
        let service = StubAuthService(result: .failure(APIError.http(status: 401, message: "Email or password is incorrect")))
        let sut = LoginViewModel(authService: service, onLoggedIn: { loggedIn.append($0) })
        sut.email = "priya@example.com"
        sut.password = "wrongpass1"

        await sut.submit()

        XCTAssertTrue(loggedIn.isEmpty)
        XCTAssertEqual(sut.formError, "Email or password is incorrect")
        XCTAssertEqual(sut.password, "")
    }
}

@MainActor
final class HomeViewModelTests: XCTestCase {
    // US-02 AC1
    func testTransferTappedCallsCoordinator() {
        var transfers = 0
        let sut = HomeViewModel(user: User(id: "u_1", firstName: "Priya"), onTransfer: { transfers += 1 })

        sut.transferTapped()

        XCTAssertEqual(sut.greeting, "Hi, Priya")
        XCTAssertEqual(transfers, 1)
    }
}
```

## XCUITest

`LoginFlowUITests` from `mvvm.md` applies unchanged: identifiers, launch arguments and flows are the
same. Add a coordinator-specific check that the login screen is gone after signing in:

```swift
// File: <App>UITests/CoordinatorFlowUITests.swift
import XCTest

final class CoordinatorFlowUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    // US-01 AC1: after login, Home replaces Login (no way back to the login form)
    func testLoginReplacesStackWithHome() {
        let app = XCUIApplication()
        app.launchArguments = ["-ui-testing", "-use-mock-api"]
        app.launch()
        let email = app.textFields["login.email"]
        XCTAssertTrue(email.waitForExistence(timeout: 10))
        email.tap()
        email.typeText("priya@example.com")
        let password = app.secureTextFields["login.password"]
        password.tap()
        password.typeText("password123")
        app.buttons["login.submit"].tap()

        XCTAssertTrue(app.staticTexts["home.greeting"].waitForExistence(timeout: 10))
        app.swipeRight()   // edge-swipe back must not reveal Login
        XCTAssertFalse(app.textFields["login.email"].exists)
    }
}
```

## Common mistakes

- Feature view controllers importing or receiving a coordinator. Only coordinators know coordinators.
- Child coordinators created as locals and not added to `childCoordinators`: they deallocate and
  their closures go nowhere.
- Strong `self` in `onFinish`/view-model closures: coordinator ↔ view model cycles leak whole flows.
- Coordinators holding screen state. State lives in view models; coordinators build and route.
- Several navigation controllers nested in pushed screens. One per tab or flow root.
