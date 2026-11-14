# VIPER (UIKit)

> **Status:** Templates written without a build; verified on first project build (v2.0.0).

```
<App>/
├── App/                 AppDelegate, SceneDelegate, AppDependencies, AppNavigationController,
│                        ThemeStore, LaunchOptions
├── Navigation/          AppNavigator.swift (owns the UINavigationController), Route.swift
├── Core/ DesignSystem/ Resources/          (same as MVVM)
└── Modules/<Module>/    View/, Interactor/, Presenter/, Entity/, Router/, Assembly/
```

## Rules

| Part | Responsibility | May import | Knows about |
|---|---|---|---|
| **View** | `UIViewController` conforming to `<M>ViewInput`. Renders what the presenter sends, forwards events | UIKit | Presenter through `<M>ViewOutput` (strong) |
| **Presenter** | `@MainActor final class`. Turns events into interactor calls and router moves, validates fields, formats data, sends a view state | Foundation | View (`weak`, protocol), Interactor and Router **protocols** |
| **Interactor** | Business logic and data access through service protocols | Foundation | Services |
| **Entity** | Plain data for the module | Foundation | — |
| **Router** | Navigation for the module through the shared `AppNavigator` | UIKit | AppNavigator, other modules' Assemblies |
| **Assembly** | The only place that creates and wires View, Presenter, Interactor and Router | UIKit | Everything in the module + dependencies |

- Ownership: navigation controller → View → Presenter → Interactor + Router. The presenter holds the
  view **weakly** (`weak var view`), so there is no cycle.
- Presenter-to-view, presenter-to-interactor and presenter-to-router calls go through protocols:
  the presenter is unit-testable with a spy view, a stub interactor and a spy router.
- Presenter → view uses one `render(_ state: <M>ViewState)` call plus one-off commands
  (`clearPassword()`), not one setter per label.
- Destinations are built by calling the destination module's `Assembly`, never its view controller's init.
- Reuse `Core/Network/Services/AuthService.swift` and `App/AppDependencies.swift` from `mvvm.md` unchanged.

## Example: Login → Home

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
// File: Navigation/AppNavigator.swift
import UIKit

/// Shared navigation surface for module routers (the UIKit counterpart of the SwiftUI AppNavigator).
@MainActor
final class AppNavigator {
    let navigationController: UINavigationController

    init(navigationController: UINavigationController) {
        self.navigationController = navigationController
    }

    func setRoot(_ viewController: UIViewController, animated: Bool) {
        navigationController.setViewControllers([viewController], animated: animated)
    }

    func push(_ viewController: UIViewController) {
        navigationController.pushViewController(viewController, animated: true)
    }

    func presentSheet(_ viewController: UIViewController, height: CGFloat?) {
        navigationController.presentSheet(viewController, height: height)
    }

    func dismiss() {
        navigationController.dismiss(animated: true)
    }
}
```

```swift
// File: App/SceneDelegate.swift
import UIKit

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    private var dependencies: AppDependencies?
    private var navigator: AppNavigator?
    private let themeStore = ThemeStore()

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        let dependencies = AppDependencies()
        let navigator = AppNavigator(navigationController: AppNavigationController())
        navigator.setRoot(LoginAssembly.build(dependencies: dependencies, navigator: navigator), animated: false)
        #if DEBUG
        if let value = LaunchOptions.startRoute, let route = Route(launchValue: value) {
            switch route {
            case .home(let user): navigator.setRoot(HomeAssembly.build(user: user, navigator: navigator), animated: false)
            }
        }
        #endif
        window.rootViewController = navigator.navigationController
        themeStore.attach(to: window)
        window.makeKeyAndVisible()
        self.window = window
        self.dependencies = dependencies
        self.navigator = navigator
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
import UIKit

@MainActor
protocol LoginRouting: AnyObject {
    func showHome(user: User)
}

@MainActor
final class LoginRouter: LoginRouting {
    private let navigator: AppNavigator

    init(navigator: AppNavigator) {
        self.navigator = navigator
    }

    func showHome(user: User) {
        // Login is not kept in the back stack after signing in.
        navigator.setRoot(HomeAssembly.build(user: user, navigator: navigator), animated: true)
    }
}
```

```swift
// File: Modules/Login/Presenter/LoginViewState.swift
struct LoginViewState: Equatable {
    var emailError: String? = nil
    var passwordError: String? = nil
    var formError: String? = nil
    var isLoading = false
}
```

```swift
// File: Modules/Login/Presenter/LoginPresenter.swift
import Foundation

@MainActor
protocol LoginViewOutput: AnyObject {
    func didTapLogin(email: String, password: String) async
}

@MainActor
final class LoginPresenter: LoginViewOutput {
    weak var view: LoginViewInput?
    private let interactor: LoginInteractorInput
    private let router: LoginRouting
    private(set) var state = LoginViewState() {
        didSet { view?.render(state) }
    }

    init(interactor: LoginInteractorInput, router: LoginRouting) {
        self.interactor = interactor
        self.router = router
    }

    func didTapLogin(email: String, password: String) async {
        var next = LoginViewState()
        next.emailError = Validators.email(email)
        next.passwordError = Validators.password(password)
        guard next.emailError == nil, next.passwordError == nil else {
            state = next
            return
        }

        next.isLoading = true
        state = next
        do {
            let user = try await interactor.login(LoginCredentials(email: email, password: password))
            state.isLoading = false
            router.showHome(user: user)
        } catch {
            let message = (error as? LocalizedError)?.errorDescription ?? "Something went wrong. Please try again."
            state = LoginViewState(formError: message)
            view?.clearPassword()
        }
    }
}
```

```swift
// File: Modules/Login/View/LoginViewController.swift
import UIKit

@MainActor
protocol LoginViewInput: AnyObject {
    func render(_ state: LoginViewState)
    func clearPassword()
}

final class LoginViewController: UIViewController, LoginViewInput {
    private let presenter: LoginViewOutput

    private let titleLabel = AppLabel("Welcome back", style: AppTextStyles.title1)
    private let emailField = AppTextField(placeholder: "Email", keyboard: .emailAddress, contentType: .username,
                                          returnKey: .next, accessibilityID: "login.email")
    private let passwordField = AppTextField(placeholder: "Password", isSecure: true, contentType: .password,
                                             returnKey: .go, accessibilityID: "login.password")
    private let formErrorLabel = AppLabel(style: AppTextStyles.caption, color: AppColors.error)
    private let submitButton = PrimaryButton(title: "Log in")

    init(presenter: LoginViewOutput) {
        self.presenter = presenter
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = AppColors.background
        formErrorLabel.accessibilityIdentifier = "login.formError"
        submitButton.accessibilityIdentifier = "login.submit"

        let content = ScrollStackView(spacing: AppSpacing.l)
        content.install(in: view)
        content.addArrangedSubviews([titleLabel, emailField, passwordField, formErrorLabel, submitButton])

        emailField.onReturn = { [weak self] in self?.passwordField.textField.becomeFirstResponder() }
        passwordField.onReturn = { [weak self] in self?.submit() }
        submitButton.addAction(UIAction { [weak self] _ in self?.submit() }, for: .touchUpInside)
        render(LoginViewState())
    }

    // MARK: LoginViewInput

    func render(_ state: LoginViewState) {
        emailField.error = state.emailError
        passwordField.error = state.passwordError
        formErrorLabel.text = state.formError
        formErrorLabel.isHidden = state.formError == nil
        submitButton.isLoading = state.isLoading
        submitButton.isEnabled = !state.isLoading
    }

    func clearPassword() {
        passwordField.text = ""
    }

    private func submit() {
        view.endEditing(true)
        let email = emailField.text
        let password = passwordField.text
        Task { await presenter.didTapLogin(email: email, password: password) }
    }
}

#Preview("Login") {
    let navigator = AppNavigator(navigationController: AppNavigationController())
    return LoginAssembly.build(dependencies: AppDependencies(environment: .mock), navigator: navigator)
}
```

```swift
// File: Modules/Login/Assembly/LoginAssembly.swift
import UIKit

@MainActor
enum LoginAssembly {
    static func build(dependencies: AppDependencies, navigator: AppNavigator) -> UIViewController {
        let interactor = LoginInteractor(authService: dependencies.authService)
        let router = LoginRouter(navigator: navigator)
        let presenter = LoginPresenter(interactor: interactor, router: router)
        let view = LoginViewController(presenter: presenter)
        presenter.view = view
        return view
    }
}
```

```swift
// File: Modules/Home/Presenter/HomePresenter.swift
import Foundation

@MainActor
protocol HomeViewOutput: AnyObject {
    func viewDidLoad()
    func didTapTransfer()
}

@MainActor
final class HomePresenter: HomeViewOutput {
    weak var view: HomeViewInput?
    private let user: User
    private let router: HomeRouting

    init(user: User, router: HomeRouting) {
        self.user = user
        self.router = router
    }

    func viewDidLoad() {
        view?.display(greeting: "Hi, \(user.firstName)")
    }

    func didTapTransfer() {
        router.showTransfer()
    }
}
```

```swift
// File: Modules/Home/Router/HomeRouter.swift
import UIKit

@MainActor
protocol HomeRouting: AnyObject {
    func showTransfer()
}

@MainActor
final class HomeRouter: HomeRouting {
    private let navigator: AppNavigator

    init(navigator: AppNavigator) {
        self.navigator = navigator
    }

    func showTransfer() {
        // Replace with TransferAssembly.build(...) once the Transfer module exists. 320 = HTML sheet height.
        navigator.presentSheet(PlaceholderViewController(text: "Transfer", accessibilityID: "transfer.title"), height: 320)
    }
}
```

```swift
// File: Modules/Home/View/HomeViewController.swift
import UIKit

@MainActor
protocol HomeViewInput: AnyObject {
    func display(greeting: String)
}

final class HomeViewController: UIViewController, HomeViewInput {
    private let presenter: HomeViewOutput
    private let greetingLabel = AppLabel(style: AppTextStyles.title1)
    private let transferButton = PrimaryButton(title: "Transfer")

    init(presenter: HomeViewOutput) {
        self.presenter = presenter
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = AppColors.background
        greetingLabel.accessibilityIdentifier = "home.greeting"
        transferButton.accessibilityIdentifier = "home.transfer"
        transferButton.addAction(UIAction { [weak self] _ in self?.presenter.didTapTransfer() }, for: .touchUpInside)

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
        presenter.viewDidLoad()
    }

    func display(greeting: String) {
        greetingLabel.text = greeting
    }
}

#Preview("Home") {
    HomeAssembly.build(user: User(id: "u_1", firstName: "Priya"),
                       navigator: AppNavigator(navigationController: AppNavigationController()))
}
```

```swift
// File: Modules/Home/Assembly/HomeAssembly.swift
import UIKit

/// Home has no business logic, so it has no Interactor (recorded decision, not an oversight).
@MainActor
enum HomeAssembly {
    static func build(user: User, navigator: AppNavigator) -> UIViewController {
        let presenter = HomePresenter(user: user, router: HomeRouter(navigator: navigator))
        let view = HomeViewController(presenter: presenter)
        presenter.view = view
        return view
    }
}
```

## Unit test

```swift
// File: <App>Tests/Login/LoginPresenterTests.swift
import XCTest
@testable import DemoApp

private final class StubLoginInteractor: LoginInteractorInput {
    var result: Result<User, Error>
    private(set) var received: [LoginCredentials] = []
    init(result: Result<User, Error>) { self.result = result }
    func login(_ credentials: LoginCredentials) async throws -> User {
        received.append(credentials)
        return try result.get()
    }
}

@MainActor
private final class SpyLoginRouter: LoginRouting {
    private(set) var shownUsers: [User] = []
    func showHome(user: User) { shownUsers.append(user) }
}

@MainActor
private final class SpyLoginView: LoginViewInput {
    private(set) var states: [LoginViewState] = []
    private(set) var clearPasswordCalls = 0
    func render(_ state: LoginViewState) { states.append(state) }
    func clearPassword() { clearPasswordCalls += 1 }
}

@MainActor
final class LoginPresenterTests: XCTestCase {
    private let priya = User(id: "u_1", firstName: "Priya")

    // private because it returns the file-private doubles
    private func makeSUT(_ result: Result<User, Error>) -> (LoginPresenter, StubLoginInteractor, SpyLoginRouter, SpyLoginView) {
        let interactor = StubLoginInteractor(result: result)
        let router = SpyLoginRouter()
        let view = SpyLoginView()
        let presenter = LoginPresenter(interactor: interactor, router: router)
        presenter.view = view
        return (presenter, interactor, router, view)
    }

    // US-01 AC2: empty email shows an error and does not reach the interactor
    func testEmptyEmailRendersErrorAndSkipsInteractor() async {
        let (sut, interactor, router, view) = makeSUT(.success(priya))

        await sut.didTapLogin(email: "", password: "password123")

        XCTAssertEqual(view.states, [LoginViewState(emailError: "Please enter your email")])
        XCTAssertTrue(interactor.received.isEmpty)
        XCTAssertTrue(router.shownUsers.isEmpty)
    }

    // US-01 AC1: valid credentials show loading, then route to Home
    func testValidCredentialsRouteToHome() async {
        let (sut, interactor, router, view) = makeSUT(.success(priya))

        await sut.didTapLogin(email: "priya@example.com", password: "password123")

        XCTAssertEqual(view.states.map(\.isLoading), [true, false])
        XCTAssertEqual(interactor.received, [LoginCredentials(email: "priya@example.com", password: "password123")])
        XCTAssertEqual(router.shownUsers, [priya])
    }

    // US-01 AC3: wrong credentials show the server message and clear the password
    func testWrongCredentialsRenderServerMessage() async {
        let (sut, _, router, view) = makeSUT(.failure(APIError.http(status: 401, message: "Email or password is incorrect")))

        await sut.didTapLogin(email: "priya@example.com", password: "wrongpass1")

        XCTAssertEqual(view.states.last, LoginViewState(formError: "Email or password is incorrect"))
        XCTAssertEqual(view.clearPasswordCalls, 1)
        XCTAssertTrue(router.shownUsers.isEmpty)
    }
}
```

Test the interactor separately with a stub `AuthService` (it trims the email), and the Home presenter
with a spy view (`display(greeting:)` receives "Hi, Priya") and a spy router (`showTransfer()` called once).

## XCUITest

`LoginFlowUITests` from `mvvm.md` applies unchanged (same identifiers, launch arguments and mock
scenarios), including `testTransferOpensSheet` with `-start-route home`.

## Common mistakes

- Presenter importing UIKit to push view controllers. It calls the router.
- Presenter holding the view strongly: View → Presenter → View cycle, the module never deallocates.
- Forgetting `presenter.view = view` in the Assembly: the screen never updates and nothing crashes.
- Interactor formatting strings for display. Formatting belongs to the presenter.
- Modules constructing other modules' view controllers. Go through the destination's Assembly.
