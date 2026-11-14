# Clean Architecture + MVVM (UIKit)

> **Status:** Templates written without a build; verified on first project build (v2.0.0).

```
<App>/
├── App/            AppDelegate, SceneDelegate, AppNavigationController, ThemeStore, LaunchOptions
├── DI/             AppContainer.swift (composition root: use cases, view models, view controllers)
├── Presentation/<Feature>/  Views/ (<Screen>ViewController), ViewModels/
├── Navigation/     Route.swift, AppRouter.swift
├── Domain/         Entities/, UseCases/, Repositories/ (protocols)
├── Data/           Repositories/ (implementations), DataSources/Remote (endpoints), DataSources/Mock,
│                   DTOs/, Mappers/
├── Core/           Network (APIClient, MockAPIClient, AppEnvironment), Storage, Utilities, Extensions
├── DesignSystem/   Tokens/, Components/
└── Resources/      Assets.xcassets, Fonts/, MockData/
```

## Dependency rule

```
Presentation ──▶ Domain ◀── Data ──▶ Core/Network
```

- **Domain** is pure Swift: entities, use-case protocols and implementations, repository
  protocols. No UIKit, no Combine, no `Codable` DTOs, no URLs.
- **Data** implements the repository protocols. DTOs mirror the API JSON exactly. Mappers convert
  DTO → Entity. The rest of the app never sees a DTO.
- **Presentation** is MVVM with Combine: view models (`ObservableObject`, `@Published`) depend on
  **use-case protocols** only; view controllers bind to them and ask `AppRouter` to navigate.
- **DI/AppContainer** is the only place that knows the concrete types. In UIKit it also builds the
  view controllers (there is no SwiftUI view tree to do it), taking the router as a parameter.
- Unit-test seams: use cases (stub repository), view models (stub use case), mappers (fixture
  JSON → entity), repositories (MockAPIClient with fixture files).

## Example: Login → Home

Domain and Data contain no UI code and are identical to `../ios-swiftui/clean-mvvm.md`; they are
repeated here so this file is complete.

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
import UIKit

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

    // View controllers (the router is passed in; the container never holds it)
    func makeLoginViewController(router: AppRouter) -> UIViewController {
        LoginViewController(viewModel: makeLoginViewModel(), router: router)
    }

    func makeHomeViewController(user: User, router: AppRouter) -> UIViewController {
        HomeViewController(viewModel: makeHomeViewModel(user: user), router: router)
    }
}
```

```swift
// File: Navigation/Route.swift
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

@MainActor
final class AppRouter {
    let navigationController: UINavigationController
    private let container: AppContainer

    init(navigationController: UINavigationController, container: AppContainer) {
        self.navigationController = navigationController
        self.container = container
    }

    func start() {
        navigationController.setViewControllers([container.makeLoginViewController(router: self)], animated: false)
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
            navigationController.setViewControllers([container.makeHomeViewController(user: user, router: self)],
                                                    animated: animated)
        }
    }

    func presentTransfer() {
        // Replace with container.makeTransferViewController(router: self). 320 = HTML sheet height.
        navigationController.presentSheet(PlaceholderViewController(text: "Transfer", accessibilityID: "transfer.title"),
                                          height: 320)
    }

    func pop() { navigationController.popViewController(animated: true) }
}
```

```swift
// File: App/SceneDelegate.swift
import UIKit

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    private var container: AppContainer?
    private var router: AppRouter?
    private let themeStore = ThemeStore()

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        let container = AppContainer()
        let router = AppRouter(navigationController: AppNavigationController(), container: container)
        router.start()   // applies -start-route in DEBUG
        window.rootViewController = router.navigationController
        themeStore.attach(to: window)
        window.makeKeyAndVisible()
        self.window = window
        self.container = container
        self.router = router
    }
}
```

```swift
// File: Presentation/Login/ViewModels/LoginViewModel.swift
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

    private let loginUseCase: LoginUseCase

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
// File: Presentation/Login/Views/LoginViewController.swift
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
        viewModel.$loggedInUser
            .compactMap { $0 }
            .sink { [weak self] user in self?.router.show(.home(user)) }
            .store(in: &cancellables)
    }

    private func submit() {
        view.endEditing(true)
        Task { await viewModel.submit() }
    }
}

#Preview("Login") {
    let container = AppContainer(environment: .mock)
    let router = AppRouter(navigationController: AppNavigationController(), container: container)
    return container.makeLoginViewController(router: router)
}
```

```swift
// File: Presentation/Home/ViewModels/HomeViewModel.swift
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
// File: Presentation/Home/Views/HomeViewController.swift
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
    let container = AppContainer(environment: .mock)
    let router = AppRouter(navigationController: AppNavigationController(), container: container)
    return container.makeHomeViewController(user: User(id: "u_1", firstName: "Priya"), router: router)
}
```

## Unit test

```swift
// File: <App>Tests/Login/LoginTests.swift
import XCTest
@testable import DemoApp

private final class StubAuthRepository: AuthRepository {
    var result: Result<User, Error>
    private(set) var emails: [String] = []
    init(result: Result<User, Error>) { self.result = result }
    func login(email: String, password: String) async throws -> User {
        emails.append(email)
        return try result.get()
    }
}

private final class StubLoginUseCase: LoginUseCase {
    var result: Result<User, Error>
    private(set) var calls = 0
    init(result: Result<User, Error>) { self.result = result }
    func execute(email: String, password: String) async throws -> User {
        calls += 1
        return try result.get()
    }
}

final class LoginUseCaseTests: XCTestCase {
    // US-01 AC1: the email is trimmed before it reaches the repository
    func testExecuteTrimsEmail() async throws {
        let repository = StubAuthRepository(result: .success(User(id: "u_1", firstName: "Priya")))
        let sut = DefaultLoginUseCase(repository: repository)

        let user = try await sut.execute(email: "  priya@example.com \n", password: "password123")

        XCTAssertEqual(repository.emails, ["priya@example.com"])
        XCTAssertEqual(user.firstName, "Priya")
    }
}

@MainActor
final class LoginViewModelTests: XCTestCase {
    // US-01 AC2: invalid input never reaches the use case
    func testInvalidInputSkipsUseCase() async {
        let useCase = StubLoginUseCase(result: .success(User(id: "u_1", firstName: "Priya")))
        let sut = LoginViewModel(loginUseCase: useCase)
        sut.email = "priya@"
        sut.password = "short"

        await sut.submit()

        XCTAssertEqual(sut.emailError, "Please enter a valid email")
        XCTAssertEqual(sut.passwordError, "Password must be at least 8 characters")
        XCTAssertEqual(useCase.calls, 0)
    }

    // US-01 AC3
    func testUseCaseErrorShowsMessage() async {
        let useCase = StubLoginUseCase(result: .failure(APIError.http(status: 401, message: "Email or password is incorrect")))
        let sut = LoginViewModel(loginUseCase: useCase)
        sut.email = "priya@example.com"
        sut.password = "wrongpass1"

        await sut.submit()

        XCTAssertEqual(sut.formError, "Email or password is incorrect")
        XCTAssertEqual(sut.password, "")
        XCTAssertNil(sut.loggedInUser)
    }
}

final class UserMapperTests: XCTestCase {
    func testLoginResponseFixtureMapsToDomainUser() throws {
        let json = Data(#"{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }"#.utf8)
        let dto = try JSONDecoder.api.decode(LoginResponseDTO.self, from: json)
        XCTAssertEqual(dto.user.toDomain(), User(id: "u_1", firstName: "Priya"))
    }
}
```

## XCUITest

`LoginFlowUITests` from `mvvm.md` applies unchanged (same identifiers, launch arguments and mock
scenarios), including `testTransferOpensSheet` with `-start-route home`.

## Common mistakes

- `Codable` on domain entities "to save time". DTOs and entities diverge as soon as the API changes; keep both.
- View models calling repositories directly. Go through a use case, even a thin one.
- Domain importing UIKit, Combine or `Core/Network` types (`Endpoint`, `APIError`). Map errors into
  domain errors in the repository if the UI needs to tell them apart.
- `AppContainer` storing the router or view controllers: it builds them and lets go.
- View controllers created with `init` outside the container. Every screen comes from `AppContainer`.
