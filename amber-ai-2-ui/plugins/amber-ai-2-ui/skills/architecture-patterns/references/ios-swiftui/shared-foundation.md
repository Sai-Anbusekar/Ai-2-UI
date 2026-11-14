# Shared foundation (all architectures)

These files are the same for every architecture. Folder names follow the scaffold
(`Core/`, `DesignSystem/`, `App/`). In Clean Architecture, `Core/Network` stays as infrastructure
used by the `Data` layer. Replace every sample value with the measured value from
`Design_System.md`. Each block starts with its file path.

Conventions:
- iOS 17+, Swift 5 language mode, `@Observable` state, `async/await`, no third-party dependencies
  unless the existing project already uses them.
- Accessibility identifiers: `<screen>.<element>` (`login.email`, `login.submit`, `home.greeting`).
  UI tests and visual QA rely on them.
- Launch arguments (debug and test builds): `-use-mock-api`, `-api-base-url <url>`,
  `-mock-scenario <mockFile>=<scenario>`, `-ui-testing`, `-start-route <route>`.

## Networking

```swift
// File: Core/Network/Endpoint.swift
import Foundation

enum HTTPMethod: String {
    case get = "GET", post = "POST", put = "PUT", patch = "PATCH", delete = "DELETE"
}

/// One API call. `mockFile` names the JSON file in Resources/MockData that MockAPIClient serves.
struct Endpoint<Response: Decodable> {
    var path: String
    var method: HTTPMethod = .get
    var query: [URLQueryItem] = []
    var headers: [String: String] = [:]
    var body: (any Encodable)? = nil
    var requiresAuth: Bool = true
    var mockFile: String
}

/// Use for 204 / ignored bodies.
struct EmptyResponse: Decodable {}
```

```swift
// File: Core/Network/APIError.swift
import Foundation

enum APIError: Error, Equatable, LocalizedError {
    case invalidURL
    case unauthorized
    case http(status: Int, message: String?)
    case decoding(String)
    case transport(String)
    case mockNotFound(String)

    /// Use the design's own error copy wherever the HTML shows one.
    var errorDescription: String? {
        switch self {
        case .invalidURL: return "Invalid request."
        case .unauthorized: return "Your session has expired. Please sign in again."
        case .http(_, let message): return message ?? "Something went wrong. Please try again."
        case .decoding: return "We received an unexpected response."
        case .transport: return "Check your internet connection and try again."
        case .mockNotFound(let name): return "Mock data \(name).json not found."
        }
    }
}

/// Server error body (matches the error model in the API report / proposed spec).
struct ServerErrorBody: Decodable {
    let code: String?
    let message: String?
}

extension JSONDecoder {
    static var api: JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }
}

extension JSONEncoder {
    static var api: JSONEncoder {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        return encoder
    }
}
```

```swift
// File: Core/Network/APIClient.swift
import Foundation

protocol APIClient {
    func send<Response: Decodable>(_ endpoint: Endpoint<Response>) async throws -> Response
}

final class URLSessionAPIClient: APIClient {
    private let baseURL: URL
    private let session: URLSession
    private let tokenStore: TokenStore
    private let decoder: JSONDecoder
    private let encoder: JSONEncoder

    init(baseURL: URL, session: URLSession = .shared, tokenStore: TokenStore,
         decoder: JSONDecoder = .api, encoder: JSONEncoder = .api) {
        self.baseURL = baseURL
        self.session = session
        self.tokenStore = tokenStore
        self.decoder = decoder
        self.encoder = encoder
    }

    func send<Response: Decodable>(_ endpoint: Endpoint<Response>) async throws -> Response {
        guard var components = URLComponents(url: baseURL.appendingPathComponent(endpoint.path),
                                             resolvingAgainstBaseURL: false) else { throw APIError.invalidURL }
        if !endpoint.query.isEmpty { components.queryItems = endpoint.query }
        guard let url = components.url else { throw APIError.invalidURL }

        var request = URLRequest(url: url)
        request.httpMethod = endpoint.method.rawValue
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        for (field, value) in endpoint.headers { request.setValue(value, forHTTPHeaderField: field) }
        if endpoint.requiresAuth, let token = tokenStore.accessToken {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        if let body = endpoint.body {
            request.httpBody = try encoder.encode(body)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw APIError.transport(error.localizedDescription)
        }
        guard let http = response as? HTTPURLResponse else { throw APIError.transport("No HTTP response") }
        switch http.statusCode {
        case 200..<300:
            break
        case 401 where endpoint.requiresAuth:
            throw APIError.unauthorized   // expired session; a failed login (public endpoint) falls through
        default:
            let message = (try? decoder.decode(ServerErrorBody.self, from: data))?.message
            throw APIError.http(status: http.statusCode, message: message)
        }
        if data.isEmpty, let empty = EmptyResponse() as? Response { return empty }
        do {
            return try decoder.decode(Response.self, from: data)
        } catch {
            throw APIError.decoding(String(describing: error))
        }
    }
}
```

```swift
// File: Core/Network/Mock/MockAPIClient.swift
import Foundation

/// Serves Resources/MockData/<mockFile>.json with a small delay so loading states are visible.
/// `-mock-scenario <mockFile>=<scenario>` loads <mockFile>__<scenario>.json instead.
/// A mock file containing "__httpStatus": 401 (or any non-2xx) simulates that error.
final class MockAPIClient: APIClient {
    private let bundle: Bundle
    private let latency: Duration
    private let decoder: JSONDecoder
    private let scenarios: [String: String]

    init(bundle: Bundle = .main,
         latency: Duration = .milliseconds(400),
         scenarios: [String: String] = MockAPIClient.scenariosFromLaunchArguments(),
         decoder: JSONDecoder = .api) {
        self.bundle = bundle
        self.latency = latency
        self.scenarios = scenarios
        self.decoder = decoder
    }

    func send<Response: Decodable>(_ endpoint: Endpoint<Response>) async throws -> Response {
        if latency > .zero { try await Task.sleep(for: latency) }
        let name = scenarios[endpoint.mockFile].map { "\(endpoint.mockFile)__\($0)" } ?? endpoint.mockFile
        guard let url = bundle.url(forResource: name, withExtension: "json") else {
            throw APIError.mockNotFound(name)
        }
        let data = try Data(contentsOf: url)
        if let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let status = object["__httpStatus"] as? Int, !(200..<300).contains(status) {
            if status == 401 && endpoint.requiresAuth { throw APIError.unauthorized }
            throw APIError.http(status: status, message: object["message"] as? String)
        }
        if let empty = EmptyResponse() as? Response { return empty }
        do {
            return try decoder.decode(Response.self, from: data)
        } catch {
            throw APIError.decoding(String(describing: error))
        }
    }

    static func scenariosFromLaunchArguments(_ arguments: [String] = ProcessInfo.processInfo.arguments) -> [String: String] {
        var result: [String: String] = [:]
        for (index, argument) in arguments.enumerated() where argument == "-mock-scenario" && index + 1 < arguments.count {
            let parts = arguments[index + 1].split(separator: "=", maxSplits: 1).map(String.init)
            if parts.count == 2 { result[parts[0]] = parts[1] }
        }
        return result
    }
}
```

```swift
// File: Core/Network/AppEnvironment.swift
import Foundation

enum AppEnvironment {
    case mock
    case live(baseURL: URL)

    /// Launch arguments win (`-use-mock-api`, `-api-base-url <url>`); otherwise `defaultEnvironment`.
    static var current: AppEnvironment {
        let arguments = ProcessInfo.processInfo.arguments
        if arguments.contains("-use-mock-api") { return .mock }
        if let value = LaunchOptions.value(after: "-api-base-url"), let url = URL(string: value) {
            return .live(baseURL: url)
        }
        return defaultEnvironment
    }

    /// Phase 3 sets this: `.mock` when no API docs were provided, otherwise `.live(baseURL:)` from the docs.
    static let defaultEnvironment: AppEnvironment = .mock

    func makeClient(tokenStore: TokenStore) -> APIClient {
        switch self {
        case .mock: return MockAPIClient()
        case .live(let baseURL): return URLSessionAPIClient(baseURL: baseURL, tokenStore: tokenStore)
        }
    }
}
```

```swift
// File: Core/Storage/TokenStore.swift
import Foundation
import Security

protocol TokenStore: AnyObject {
    var accessToken: String? { get set }
}

/// Tests and UI tests.
final class InMemoryTokenStore: TokenStore {
    var accessToken: String?
    init(accessToken: String? = nil) { self.accessToken = accessToken }
}

/// Production: tokens never go to UserDefaults.
final class KeychainTokenStore: TokenStore {
    private let service: String
    private let account = "accessToken"

    init(service: String = Bundle.main.bundleIdentifier ?? "app") {
        self.service = service
    }

    var accessToken: String? {
        get {
            var query = baseQuery
            query[kSecReturnData as String] = true
            query[kSecMatchLimit as String] = kSecMatchLimitOne
            var item: CFTypeRef?
            guard SecItemCopyMatching(query as CFDictionary, &item) == errSecSuccess,
                  let data = item as? Data else { return nil }
            return String(data: data, encoding: .utf8)
        }
        set {
            SecItemDelete(baseQuery as CFDictionary)
            guard let value = newValue, let data = value.data(using: .utf8) else { return }
            var attributes = baseQuery
            attributes[kSecValueData as String] = data
            attributes[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            SecItemAdd(attributes as CFDictionary, nil)
        }
    }

    private var baseQuery: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: account]
    }
}
```

```swift
// File: App/LaunchOptions.swift
import Foundation

enum LaunchOptions {
    static var isUITesting: Bool { ProcessInfo.processInfo.arguments.contains("-ui-testing") }
    /// Debug/visual-QA only: open the app directly on a route, e.g. `-start-route home`.
    static var startRoute: String? { value(after: "-start-route") }

    static func value(after flag: String, in arguments: [String] = ProcessInfo.processInfo.arguments) -> String? {
        guard let index = arguments.firstIndex(of: flag), index + 1 < arguments.count else { return nil }
        return arguments[index + 1]
    }
}
```

```swift
// File: Core/Utilities/Validators.swift
import Foundation

/// Messages are copied verbatim from the HTML validation states (Screen_Specifications.md).
enum Validators {
    static func email(_ value: String) -> String? {
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { return "Please enter your email" }
        let pattern = #"^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$"#
        return trimmed.range(of: pattern, options: [.regularExpression, .caseInsensitive]) == nil
            ? "Please enter a valid email" : nil
    }

    static func password(_ value: String) -> String? {
        value.count < 8 ? "Password must be at least 8 characters" : nil
    }
}
```

## Design system

```swift
// File: DesignSystem/Tokens/Color+Hex.swift
import SwiftUI

extension Color {
    /// "#RGB", "#RRGGBB" or "#RRGGBBAA" (CSS order), with an optional extra opacity.
    init(hex: String, opacity: Double = 1) {
        var value = hex.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: "#", with: "")
        if value.count == 3 { value = value.map { "\($0)\($0)" }.joined() }
        var number: UInt64 = 0
        Scanner(string: value).scanHexInt64(&number)
        let red, green, blue, alpha: Double
        if value.count == 8 {
            red = Double((number >> 24) & 0xFF) / 255
            green = Double((number >> 16) & 0xFF) / 255
            blue = Double((number >> 8) & 0xFF) / 255
            alpha = Double(number & 0xFF) / 255
        } else {
            red = Double((number >> 16) & 0xFF) / 255
            green = Double((number >> 8) & 0xFF) / 255
            blue = Double(number & 0xFF) / 255
            alpha = 1
        }
        self.init(.sRGB, red: red, green: green, blue: blue, opacity: alpha * opacity)
    }
}

extension LinearGradient {
    /// CSS `linear-gradient(<angle>deg, …)`: 0deg points up, 90deg points right.
    /// (Exact for square boxes; for wide boxes CSS stretches the line to the corners, so check visually.)
    init(cssAngle degrees: Double, stops: [Gradient.Stop]) {
        let radians = degrees * .pi / 180
        let dx = sin(radians) / 2
        let dy = cos(radians) / 2
        self.init(stops: stops,
                  startPoint: UnitPoint(x: 0.5 - dx, y: 0.5 + dy),
                  endPoint: UnitPoint(x: 0.5 + dx, y: 0.5 - dy))
    }
}
```

```swift
// File: DesignSystem/Tokens/AppColors.swift
import SwiftUI

/// Values from Documentation/Design_System.md (measured in the browser). Never approximate.
enum AppColors {
    static let primary = Color(hex: "#1A73E8")
    static let background = Color(hex: "#F7F8FA")
    static let surface = Color(hex: "#FFFFFF")
    static let textPrimary = Color(hex: "#1F2937")
    static let textSecondary = Color(hex: "#6B7280")
    static let border = Color(hex: "#E5E7EB")
    static let error = Color(hex: "#D93025")
}

enum AppGradients {
    /// CSS: linear-gradient(135deg, #1A73E8 0%, #6C5CE7 100%)
    static let balanceCard = LinearGradient(cssAngle: 135, stops: [
        .init(color: Color(hex: "#1A73E8"), location: 0),
        .init(color: Color(hex: "#6C5CE7"), location: 1),
    ])
}

enum AppSpacing {
    static let xs: CGFloat = 4
    static let s: CGFloat = 8
    static let m: CGFloat = 16
    static let l: CGFloat = 24
}

enum AppRadius {
    static let button: CGFloat = 8
    static let card: CGFloat = 12
    static let sheet: CGFloat = 20
}
```

```swift
// File: DesignSystem/Tokens/AppTypography.swift
import SwiftUI
import UIKit
import CoreText

enum FontRegistrar {
    /// Registers every bundled .ttf/.otf once at launch, so no Info.plist UIAppFonts entry is needed.
    static func registerAll(bundle: Bundle = .main) {
        let urls = ["ttf", "otf"].flatMap { bundle.urls(forResourcesWithExtension: $0, subdirectory: nil) ?? [] }
        for url in urls {
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
    }
}

/// One CSS text style. `fontName` is the PostScript name (check with `fc-scan` or Font Book).
struct TextStyleToken {
    var fontName: String?
    var size: CGFloat
    var weight: Font.Weight = .regular
    var lineHeight: CGFloat?
    var letterSpacing: CGFloat = 0
    var uppercase = false

    var uiFont: UIFont {
        if let fontName, let font = UIFont(name: fontName, size: size) { return font }
        return .systemFont(ofSize: size, weight: weight.uiFontWeight)
    }

    /// Custom fonts scale with Dynamic Type; at the default size they match the CSS exactly.
    var font: Font {
        if let fontName, UIFont(name: fontName, size: size) != nil { return .custom(fontName, size: size) }
        return .system(size: size, weight: weight)
    }
}

enum AppTextStyles {
    static let title1 = TextStyleToken(fontName: "Inter-SemiBold", size: 28, weight: .semibold, lineHeight: 34, letterSpacing: -0.2)
    static let body = TextStyleToken(fontName: "Inter-Regular", size: 16, lineHeight: 24)
    static let caption = TextStyleToken(fontName: "Inter-Regular", size: 13, lineHeight: 18)
    static let button = TextStyleToken(fontName: "Inter-SemiBold", size: 16, weight: .semibold, lineHeight: 20)
}

private extension Font.Weight {
    var uiFontWeight: UIFont.Weight {
        switch self {
        case .ultraLight: return .ultraLight
        case .thin: return .thin
        case .light: return .light
        case .medium: return .medium
        case .semibold: return .semibold
        case .bold: return .bold
        case .heavy: return .heavy
        case .black: return .black
        default: return .regular
        }
    }
}

struct TextStyleModifier: ViewModifier {
    let style: TextStyleToken
    let color: Color

    func body(content: Content) -> some View {
        // CSS line-height spreads extra space above and below each line. SwiftUI's lineSpacing only
        // adds it between lines, so the remaining half goes into vertical padding.
        let extra = max(0, (style.lineHeight ?? style.uiFont.lineHeight) - style.uiFont.lineHeight)
        content
            .font(style.font)
            .kerning(style.letterSpacing)
            .lineSpacing(extra)
            .padding(.vertical, extra / 2)
            .textCase(style.uppercase ? .uppercase : nil)
            .foregroundStyle(color)
    }
}

extension View {
    func textStyle(_ style: TextStyleToken, color: Color = AppColors.textPrimary) -> some View {
        modifier(TextStyleModifier(style: style, color: color))
    }
}
```

```swift
// File: DesignSystem/Components/PrimaryButtonStyle.swift
import SwiftUI

struct PrimaryButtonStyle: ButtonStyle {
    var isLoading = false
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        ZStack {
            configuration.label
                .textStyle(AppTextStyles.button, color: .white)
                .opacity(isLoading ? 0 : 1)
            if isLoading {
                ProgressView().tint(.white)
            }
        }
        .frame(maxWidth: .infinity, minHeight: 48)
        .background(AppColors.primary.opacity(configuration.isPressed ? 0.85 : 1),
                    in: RoundedRectangle(cornerRadius: AppRadius.button, style: .continuous))
        .opacity(isEnabled ? 1 : 0.4)
        .contentShape(Rectangle())
    }
}
```

```swift
// File: DesignSystem/Components/AppTextField.swift
import SwiftUI

struct AppTextField: View {
    let title: String
    @Binding var text: String
    var error: String?
    var isSecure = false
    var keyboard: UIKeyboardType = .default
    var accessibilityID: String

    @State private var isRevealed = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: AppSpacing.s) {
                Group {
                    if isSecure && !isRevealed {
                        SecureField(title, text: $text)
                    } else {
                        TextField(title, text: $text)
                    }
                }
                .textStyle(AppTextStyles.body)
                .keyboardType(keyboard)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .accessibilityIdentifier(accessibilityID)

                if isSecure {
                    Button { isRevealed.toggle() } label: {
                        Image("ic_eye").renderingMode(.template).foregroundStyle(AppColors.textSecondary)
                    }
                    .accessibilityLabel(isRevealed ? "Hide password" : "Show password")
                    .accessibilityIdentifier(accessibilityID + ".reveal")
                }
            }
            .padding(.horizontal, AppSpacing.m)
            .frame(height: 48)
            .background(AppColors.surface, in: RoundedRectangle(cornerRadius: AppRadius.button))
            .overlay(RoundedRectangle(cornerRadius: AppRadius.button)
                .stroke(error == nil ? AppColors.border : AppColors.error, lineWidth: 1))

            if let error {
                Text(error)
                    .textStyle(AppTextStyles.caption, color: AppColors.error)
                    .accessibilityIdentifier(accessibilityID + ".error")
            }
        }
    }
}
```

## Mock data

`Resources/MockData/auth_login.json` (the file name is the endpoint's `mockFile`):

```json
{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }
```

`Resources/MockData/auth_login__invalid_credentials.json`:

```json
{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }
```

File names must be unique across the whole bundle. Synchronized folders copy resources flat into the app bundle.
