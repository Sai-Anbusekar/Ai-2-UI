---
name: test-generation
description: Phase 5 of Amber AI 2 UI, run per platform target. Generates unit tests (state holders, validators, mappers, mock API decoding) and UI/e2e tests derived from user-story acceptance criteria, runs them on a simulator or emulator, fixes or reports failures, and writes Test_Cases.md and Test_Report.md with real results. iOS uses XCTest/XCUITest, Android Compose JUnit + Compose UI tests, KMP kotlin.test, Flutter flutter_test + integration_test, React Native Jest + Testing Library + e2e. Use only when the user selected tests at intake.
---

# Test generation

Inputs: `state.inputs.tests` (types, framework), `Documentation/User_Stories.md`, the implemented
app, `Documentation/Navigation_Flow.md`, mock data and scenarios.

## Platform targets

Test_Cases.md is written once and shared, because the cases come from the acceptance criteria and are
the same for every platform. The test code and the run commands are per target:

| Target | Unit tests | UI / e2e tests | Run |
|---|---|---|---|
| `ios-swiftui`, `ios-uikit` | XCTest (or Swift Testing) | XCUITest | as in section 3 |
| `android-compose` | JUnit4 + coroutines test | Compose UI test (`createAndroidComposeRule`) on the AVD | `references/android-compose/PLATFORM.md` |
| `android-kmp` | kotlin.test in commonTest | Compose UI test (Android instrumented); iOS via XCUITest where possible | `references/android-kmp/PLATFORM.md` |
| `flutter` | flutter_test (bloc_test / ProviderContainer) | integration_test on simulator/emulator | `references/flutter/PLATFORM.md` |
| `react-native` | Jest + @testing-library/react-native | e2e tool from PLATFORM.md | `references/react-native/PLATFORM.md` |

The XCTest examples below show the pattern: one behaviour per test, AC id in a comment, test ids
`<screen>.<element>`, mock scenarios for error paths, no sleeps. Each target's architecture reference
has the same Login → Home tests in its own language. Results go to `Documentation/<target id>/Test_Report.md`.

## 1. Plan: Test_Cases.md first

Write `Documentation/Test_Cases.md` before writing code. One row per test case:

| ID | Type | Story / AC | Screen | Preconditions / launch args | Steps | Expected | Automated in |
|---|---|---|---|---|---|---|---|
| TC-001 | UI | US-01 AC1 | Login | `-ui-testing -use-mock-api` | type valid email + password, tap Log in | Home greeting "Hi, Priya" | `LoginFlowUITests.testValidLoginShowsHomeGreeting` |
| TC-002 | Unit | US-01 AC2 | Login | — | submit with empty email | `emailError == "Please enter your email"`, service not called | `LoginViewModelTests.testSubmitWithEmptyEmailShowsErrorAndSkipsService` |

Coverage targets:
- **Unit**: every acceptance criterion with logic behind it (validation, state transitions,
  formatting, error mapping, navigation outcome). Every validator. Every DTO→entity mapper. Mock
  JSON decodes into its DTO, for every endpoint and scenario (catches drift between mocks and models).
- **UI**: every Must story's positive path, its main negative path, and navigation expectations
  (back, dismiss, tab switch). Error scenarios via `-mock-scenario <mockFile>=<scenario>`.
- **Integration** (if selected): repository + `MockAPIClient` with the real mock files (no stubs) end to end.
- **API** (if selected and live testing was allowed): `URLSessionAPIClient` against the test base
  URL, read-only endpoints only, skipped (`XCTSkip`) when `API_BASE_URL` is not set in the scheme
  environment. Never commit credentials.

## 2. Write the tests

Folders: `<Name>Tests/<Feature>/…Tests.swift`, `<Name>UITests/<Flow>UITests.swift`, test doubles in
`<Name>Tests/Doubles/`. Synchronized folders pick them up automatically.

Unit test pattern (XCTest; translate 1:1 to Swift Testing `@Test`/`#expect` if that was chosen):

```swift
import XCTest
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

    // US-01 AC3: wrong credentials show the server message and clear the password
    func testSubmitWithWrongCredentialsShowsServerMessage() async {
        let service = StubAuthService(result: .failure(APIError.http(status: 401, message: "Email or password is incorrect")))
        let sut = LoginViewModel(authService: service)
        sut.email = "priya@example.com"
        sut.password = "wrongpass1"

        await sut.submit()

        XCTAssertEqual(sut.formError, "Email or password is incorrect")
        XCTAssertEqual(sut.password, "")
    }
}

final class MockDataContractTests: XCTestCase {
    func testLoginMockDecodesAndErrorScenarioThrows() async throws {
        let bundle = Bundle(for: AppDependencies.self)   // any class from the app target
        let client = MockAPIClient(bundle: bundle, latency: .zero, scenarios: [:])
        let response = try await client.send(AuthEndpoints.login(LoginRequest(email: "a@b.co", password: "x")))
        XCTAssertEqual(response.user.firstName, "Priya")

        let failing = MockAPIClient(bundle: bundle, latency: .zero, scenarios: ["auth_login": "invalid_credentials"])
        do {
            _ = try await failing.send(AuthEndpoints.login(LoginRequest(email: "a@b.co", password: "x")))
            XCTFail("expected error")
        } catch let error as APIError {
            XCTAssertEqual(error, .http(status: 401, message: "Email or password is incorrect"))
        }
    }
}
```

For MVVM-C, assert the outcome closure was called. For VIPER, give the presenter a spy router and a
stub interactor, and test the interactor separately. For Clean Architecture, test use cases with a
stub repository and view models with a stub use case.

UI test pattern (identifiers come from the `<screen>.<element>` convention):

```swift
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

    // US-01 AC1
    func testValidLoginShowsHomeGreeting() {
        let app = launch()
        let email = app.textFields["login.email"]
        XCTAssertTrue(email.waitForExistence(timeout: 10))
        email.tap()
        email.typeText("priya@example.com")
        let password = app.secureTextFields["login.password"]
        password.tap()
        password.typeText("password123")
        app.buttons["login.submit"].tap()

        let greeting = app.staticTexts["home.greeting"]
        XCTAssertTrue(greeting.waitForExistence(timeout: 10))
        XCTAssertEqual(greeting.label, "Hi, Priya")
    }

    // US-01 AC3 (mock error scenario)
    func testWrongCredentialsShowServerMessage() {
        let app = launch(["-mock-scenario", "auth_login=invalid_credentials"])
        let email = app.textFields["login.email"]
        XCTAssertTrue(email.waitForExistence(timeout: 10))
        email.tap()
        email.typeText("priya@example.com")
        let password = app.secureTextFields["login.password"]
        password.tap()
        password.typeText("wrongpass1")
        app.buttons["login.submit"].tap()
        let error = app.staticTexts["login.formError"]
        XCTAssertTrue(error.waitForExistence(timeout: 10))
        XCTAssertEqual(error.label, "Email or password is incorrect")
    }
}
```

Rules: no `sleep`, always `waitForExistence`. One behaviour per test. Test names state the
behaviour. Each test has a comment with its story/AC ID.

## 3. Run

```bash
xcodebuild -project <p> -scheme <Name> -destination 'id=<UDID>' -derivedDataPath <out>/.build \
  -parallel-testing-enabled NO -resultBundlePath <out>/.build/TestResults.xcresult test 2>&1 | tail -80
```
- Use the simulator **UDID** from intake. Destinations given by name sometimes fail to resolve.
- Keep `-parallel-testing-enabled NO`. Parallel runs clone the simulator, and a UI-test runner on a
  clone can fail to start ("Timed out waiting for AX loaded notification"). That marks the run as
  failed even when every test passes. If a runner still fails to initialise, rerun once before
  treating it as a real failure, and report it as infrastructure, not as a test failure.
- Delete an old `.xcresult` at that path first (xcodebuild refuses to overwrite it).
- UI tests are slow (about a minute to start). Run in the background when the suite is large.
- Summary: `xcrun xcresulttool get test-results summary --path <out>/.build/TestResults.xcresult`.

## 4. Fix loop

For each failure decide: **app bug** (fix the app, mention it in the report), **test bug** (fix the
test), or **requirement ambiguity** (keep the test, mark it `XCTExpectFailure("Q7: …")` and list it
as an open question). Never delete or weaken a test just to get a green run. At most 3 fix rounds,
then report what still fails.

## 5. Test_Report.md

```markdown
# Test report — <date>
Command: … · Simulator: iPhone 16 Pro (iOS 26.x) · Duration: …
| Suite | Tests | Passed | Failed | Skipped |
## Failures (with cause and status)
## Acceptance-criteria coverage
| Story | ACs | Automated | Manual only | Not covered (why) |
## App bugs found and fixed by tests
```
The numbers come from the xcresult, not from memory.
