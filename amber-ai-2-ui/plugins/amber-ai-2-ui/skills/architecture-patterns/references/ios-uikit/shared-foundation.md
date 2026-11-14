# Shared foundation, UIKit (all architectures)

> **Status:** Templates written without a build; verified on first project build (v2.0.0).
> Treat compiler errors in these files as template bugs: fix them in the project and report them.

These files are the same for every UIKit architecture. Folder names follow the scaffold
(`App/`, `Core/`, `DesignSystem/`, `Resources/`). Read `PLATFORM.md` first. Replace every sample
value with the measured value from `Design_System.md`. Each block starts with its file path.

Conventions:
- iOS 17+, Swift 5 language mode, programmatic UIKit (no storyboards, no XIBs), Auto Layout with
  anchors, Combine for view-model → view-controller binding, `async/await` for work. No third-party
  dependencies unless the existing project already uses them.
- Every UIKit type that touches views is `@MainActor` (UIKit classes already are; plain helper
  classes like routers, coordinators, presenters and view models are marked explicitly).
- Accessibility identifiers: `<screen>.<element>` set on the **leaf control** (`UITextField`,
  `UIButton`, `UILabel`), never on a container view.
- Launch arguments (debug and test builds): `-use-mock-api`, `-api-base-url <url>`,
  `-mock-scenario <mockFile>=<scenario>`, `-ui-testing`, `-start-route <route>`, plus the optional
  `-theme light|dark` (visual QA of the dark theme).

## 1. Networking, storage, launch options, validators: reuse verbatim

These files contain no UI code. Copy them **unchanged** from
`../ios-swiftui/shared-foundation.md`, section **Networking** (the blocks run from
`Core/Network/Endpoint.swift` to `Core/Utilities/Validators.swift`). They compile in a UIKit target
as-is (they import only `Foundation` and `Security`):

| File | Contents |
|---|---|
| `Core/Network/Endpoint.swift` | `HTTPMethod`, `Endpoint<Response>` (with `mockFile`), `EmptyResponse` |
| `Core/Network/APIError.swift` | `APIError` (`LocalizedError`), `ServerErrorBody`, `JSONDecoder.api`, `JSONEncoder.api` |
| `Core/Network/APIClient.swift` | `protocol APIClient`, `URLSessionAPIClient` |
| `Core/Network/Mock/MockAPIClient.swift` | `MockAPIClient` (latency, `-mock-scenario`, `__httpStatus`) |
| `Core/Network/AppEnvironment.swift` | `AppEnvironment.current` / `defaultEnvironment` / `makeClient(tokenStore:)` |
| `Core/Storage/TokenStore.swift` | `TokenStore`, `InMemoryTokenStore`, `KeychainTokenStore` |
| `App/LaunchOptions.swift` | `LaunchOptions.isUITesting`, `startRoute`, `value(after:)` |
| `Core/Utilities/Validators.swift` | `Validators.email`, `Validators.password` (copy from the HTML) |

The mock files are also identical (section **Mock data** of the SwiftUI foundation):

`Resources/MockData/auth_login.json`

```json
{ "accessToken": "mock-token", "user": { "id": "u_1", "firstName": "Priya" } }
```

`Resources/MockData/auth_login__invalid_credentials.json`

```json
{ "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect" }
```

Do **not** copy the SwiftUI design-system files (`Color+Hex.swift`, `AppTypography.swift`,
`PrimaryButtonStyle.swift`, `AppTextField.swift`): the UIKit versions below replace them and use the
same type names where that makes sense (`AppColors`, `AppSpacing`, `AppRadius`, `FontRegistrar`).

## 2. Design tokens

```swift
// File: DesignSystem/Tokens/UIColor+Hex.swift
import UIKit

extension UIColor {
    /// "#RGB", "#RRGGBB" or "#RRGGBBAA" (CSS order), with an optional extra alpha.
    convenience init(hex: String, alpha: CGFloat = 1) {
        var value = hex.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: "#", with: "")
        if value.count == 3 { value = value.map { "\($0)\($0)" }.joined() }
        var number: UInt64 = 0
        Scanner(string: value).scanHexInt64(&number)
        let red, green, blue, opacity: CGFloat
        if value.count == 8 {
            red = CGFloat((number >> 24) & 0xFF) / 255
            green = CGFloat((number >> 16) & 0xFF) / 255
            blue = CGFloat((number >> 8) & 0xFF) / 255
            opacity = CGFloat(number & 0xFF) / 255
        } else {
            red = CGFloat((number >> 16) & 0xFF) / 255
            green = CGFloat((number >> 8) & 0xFF) / 255
            blue = CGFloat(number & 0xFF) / 255
            opacity = 1
        }
        self.init(red: red, green: green, blue: blue, alpha: opacity * alpha)
    }

    /// A dynamic colour that resolves per trait collection (system or in-app theme).
    static func dynamic(light: String, dark: String) -> UIColor {
        let lightColor = UIColor(hex: light)
        let darkColor = UIColor(hex: dark)
        return UIColor { traits in traits.userInterfaceStyle == .dark ? darkColor : lightColor }
    }
}
```

```swift
// File: DesignSystem/Tokens/AppColors.swift
import UIKit

/// Values from Documentation/Design_System.md (measured in the browser). Never approximate.
/// Light values = the HTML default theme. Dark values = the HTML dark theme (`prefers-color-scheme`
/// or the design's theme toggle). If the HTML has no dark theme, use the light hex for both and
/// set `ThemeStore.supportsDarkMode = false`.
enum AppColors {
    static let primary = UIColor.dynamic(light: "#1A73E8", dark: "#8AB4F8")
    static let primaryPressed = UIColor.dynamic(light: "#1765CC", dark: "#7BA7F0")
    static let onPrimary = UIColor.dynamic(light: "#FFFFFF", dark: "#0B1220")
    static let background = UIColor.dynamic(light: "#F7F8FA", dark: "#0F1115")
    static let surface = UIColor.dynamic(light: "#FFFFFF", dark: "#1A1D23")
    static let textPrimary = UIColor.dynamic(light: "#1F2937", dark: "#F3F4F6")
    static let textSecondary = UIColor.dynamic(light: "#6B7280", dark: "#9CA3AF")
    static let border = UIColor.dynamic(light: "#E5E7EB", dark: "#2D3139")
    static let error = UIColor.dynamic(light: "#D93025", dark: "#F28B82")
    static let toastBackground = UIColor.dynamic(light: "#1F2937", dark: "#F3F4F6")
    static let onToast = UIColor.dynamic(light: "#FFFFFF", dark: "#111827")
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
// File: DesignSystem/Tokens/AppEffects.swift
import UIKit

/// CSS `linear-gradient(<angle>deg, …)`. 0deg points up, 90deg points right.
/// (Exact for square boxes; for wide boxes CSS stretches the line to the corners, so check visually.)
struct GradientToken {
    var colors: [UIColor]
    var locations: [CGFloat]
    var cssAngle: CGFloat

    func apply(to layer: CAGradientLayer, traits: UITraitCollection) {
        layer.colors = colors.map { $0.resolvedColor(with: traits).cgColor }
        layer.locations = locations.map { NSNumber(value: Double($0)) }
        let radians = cssAngle * .pi / 180
        let dx = sin(radians) / 2
        let dy = cos(radians) / 2
        layer.startPoint = CGPoint(x: 0.5 - dx, y: 0.5 + dy)
        layer.endPoint = CGPoint(x: 0.5 + dx, y: 0.5 - dy)
    }
}

/// CSS `box-shadow: <x> <y> <blur> <color with alpha>`. Spread has no CALayer equivalent:
/// emulate it with `layer.shadowPath` inset/outset by the spread.
struct ShadowToken {
    var color: UIColor
    var opacity: Float
    var x: CGFloat
    var y: CGFloat
    var blur: CGFloat
}

enum AppGradients {
    /// CSS: linear-gradient(135deg, #1A73E8 0%, #6C5CE7 100%)
    static let balanceCard = GradientToken(colors: [UIColor(hex: "#1A73E8"), UIColor(hex: "#6C5CE7")],
                                           locations: [0, 1], cssAngle: 135)
}

enum AppShadows {
    /// CSS: box-shadow: 0 4px 12px rgba(17, 24, 39, 0.08)
    static let card = ShadowToken(color: UIColor(hex: "#111827"), opacity: 0.08, x: 0, y: 4, blur: 12)
}

extension UIView {
    /// Layer colours are CGColors and do not follow the theme: call again on trait changes
    /// (components below do this with `registerForTraitChanges`).
    func applyShadow(_ shadow: ShadowToken) {
        layer.shadowColor = shadow.color.resolvedColor(with: traitCollection).cgColor
        layer.shadowOpacity = shadow.opacity
        layer.shadowOffset = CGSize(width: shadow.x, height: shadow.y)
        layer.shadowRadius = shadow.blur / 2   // CSS blur radius ≈ 2 × CALayer shadowRadius
        layer.masksToBounds = false
    }
}
```

```swift
// File: DesignSystem/Tokens/AppTypography.swift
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

/// One CSS text style. `fontName` is the PostScript name (scripts/font_names.py prints it).
struct TextStyle {
    var fontName: String?
    var size: CGFloat
    var weight: UIFont.Weight = .regular
    var lineHeight: CGFloat?
    var letterSpacing: CGFloat = 0
    var uppercase = false

    var font: UIFont {
        if let fontName, let font = UIFont(name: fontName, size: size) { return font }
        return .systemFont(ofSize: size, weight: weight)
    }

    /// CSS line-height → fixed min/max line height; CSS letter-spacing (px) → kern (pt).
    func attributes(color: UIColor,
                    alignment: NSTextAlignment = .natural,
                    lineBreakMode: NSLineBreakMode = .byWordWrapping) -> [NSAttributedString.Key: Any] {
        let font = self.font
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = alignment
        paragraph.lineBreakMode = lineBreakMode
        var attributes: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color, .kern: letterSpacing]
        if let lineHeight {
            paragraph.minimumLineHeight = lineHeight
            paragraph.maximumLineHeight = lineHeight
            // A fixed line height puts the glyphs at the bottom of the line box; CSS centres them.
            // This offset re-centres them (empirical /4, check against the HTML screenshot).
            attributes[.baselineOffset] = (lineHeight - font.lineHeight) / 4
        }
        attributes[.paragraphStyle] = paragraph
        return attributes
    }

    func attributedString(_ text: String, color: UIColor,
                          alignment: NSTextAlignment = .natural,
                          lineBreakMode: NSLineBreakMode = .byWordWrapping) -> NSAttributedString {
        NSAttributedString(string: uppercase ? text.uppercased() : text,
                           attributes: attributes(color: color, alignment: alignment, lineBreakMode: lineBreakMode))
    }
}

enum AppTextStyles {
    static let title1 = TextStyle(fontName: "Inter-SemiBold", size: 28, weight: .semibold, lineHeight: 34, letterSpacing: -0.2)
    static let body = TextStyle(fontName: "Inter-Regular", size: 16, lineHeight: 24)
    static let caption = TextStyle(fontName: "Inter-Regular", size: 13, lineHeight: 18)
    static let button = TextStyle(fontName: "Inter-SemiBold", size: 16, weight: .semibold, lineHeight: 20)
}
```

## 3. Base components

```swift
// File: Core/Extensions/UIView+Layout.swift
import UIKit

/// UIView and UILayoutGuide expose the same anchors; this lets `pin(to:)` accept either.
@MainActor
protocol LayoutAnchorProviding {
    var leadingAnchor: NSLayoutXAxisAnchor { get }
    var trailingAnchor: NSLayoutXAxisAnchor { get }
    var topAnchor: NSLayoutYAxisAnchor { get }
    var bottomAnchor: NSLayoutYAxisAnchor { get }
}

extension UIView: LayoutAnchorProviding {}
extension UILayoutGuide: LayoutAnchorProviding {}

extension UIView {
    /// Pins all four edges to `target` (a superview, its safeAreaLayoutGuide, a layout guide…).
    func pin(to target: LayoutAnchorProviding, insets: NSDirectionalEdgeInsets = .zero) {
        translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            topAnchor.constraint(equalTo: target.topAnchor, constant: insets.top),
            leadingAnchor.constraint(equalTo: target.leadingAnchor, constant: insets.leading),
            trailingAnchor.constraint(equalTo: target.trailingAnchor, constant: -insets.trailing),
            bottomAnchor.constraint(equalTo: target.bottomAnchor, constant: -insets.bottom),
        ])
    }
}
```

```swift
// File: DesignSystem/Components/AppLabel.swift
import UIKit

/// UILabel that always renders its text with a TextStyle (font, line height, kerning, case).
/// Set `text` as usual; the style is re-applied on every change.
final class AppLabel: UILabel {
    var style: TextStyle { didSet { restyle() } }
    var color: UIColor { didSet { restyle() } }
    var alignment: NSTextAlignment { didSet { restyle() } }
    var truncation: NSLineBreakMode = .byWordWrapping { didSet { restyle() } }
    private var plainText: String?

    init(_ text: String? = nil, style: TextStyle, color: UIColor = AppColors.textPrimary,
         alignment: NSTextAlignment = .natural) {
        self.style = style
        self.color = color
        self.alignment = alignment
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        numberOfLines = 0
        self.text = text
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override var text: String? {
        get { plainText }
        set {
            plainText = newValue
            restyle()
        }
    }

    private func restyle() {
        guard let plainText else {
            super.attributedText = nil
            return
        }
        // Dynamic UIColors inside attributed strings resolve at draw time, so themes just work.
        super.attributedText = style.attributedString(plainText, color: color,
                                                      alignment: alignment, lineBreakMode: truncation)
    }
}
```

```swift
// File: DesignSystem/Components/PrimaryButton.swift
import UIKit

/// Filled primary button: 48 pt min height, loading spinner, pressed and disabled (40 % alpha) states.
/// The caller sets `accessibilityIdentifier` and adds the action:
/// `button.addAction(UIAction { [weak self] _ in self?.submit() }, for: .touchUpInside)`.
final class PrimaryButton: UIButton {
    var isLoading = false {
        didSet { setNeedsUpdateConfiguration() }
    }
    var titleText: String {
        didSet {
            accessibilityLabel = titleText
            setNeedsUpdateConfiguration()
        }
    }

    init(title: String) {
        titleText = title
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        accessibilityLabel = title   // stays meaningful while the title is replaced by the spinner
        heightAnchor.constraint(greaterThanOrEqualToConstant: 48).isActive = true
        configuration = .plain()   // a configuration must exist for updateConfiguration() to run
        setNeedsUpdateConfiguration()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func updateConfiguration() {
        // .plain() so UIKit does not grey the background when disabled; we own every state.
        var config = UIButton.Configuration.plain()
        config.cornerStyle = .fixed
        config.background.cornerRadius = AppRadius.button
        config.background.backgroundColor = isHighlighted ? AppColors.primaryPressed : AppColors.primary
        config.baseForegroundColor = AppColors.onPrimary
        config.contentInsets = NSDirectionalEdgeInsets(top: 0, leading: AppSpacing.m, bottom: 0, trailing: AppSpacing.m)
        config.showsActivityIndicator = isLoading
        if !isLoading {
            var attributes = AttributeContainer()
            attributes.font = AppTextStyles.button.font
            attributes.foregroundColor = AppColors.onPrimary
            attributes.kern = AppTextStyles.button.letterSpacing
            config.attributedTitle = AttributedString(titleText, attributes: attributes)
        }
        configuration = config
        alpha = isEnabled ? 1 : 0.4
    }
}
```

```swift
// File: DesignSystem/Components/AppTextField.swift
import UIKit

/// Bordered text field with an inline error label and (for passwords) a reveal toggle.
/// Identifiers: `<id>` on the UITextField, `<id>.reveal` on the toggle, `<id>.error` on the error label.
final class AppTextField: UIView {
    /// Called on every edit (not when `text` is set in code).
    var onTextChange: ((String) -> Void)?
    /// Called when the return key is pressed (the keyboard is dismissed first).
    var onReturn: (() -> Void)?

    var text: String {
        get { textField.text ?? "" }
        set { if textField.text != newValue { textField.text = newValue } }
    }

    var error: String? {
        didSet { applyState() }
    }

    let textField = UITextField()
    private let container = UIView()
    private let revealButton = UIButton(type: .system)
    private let errorLabel = AppLabel(style: AppTextStyles.caption, color: AppColors.error)

    init(placeholder: String,
         isSecure: Bool = false,
         keyboard: UIKeyboardType = .default,
         contentType: UITextContentType? = nil,
         returnKey: UIReturnKeyType = .default,
         accessibilityID: String) {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false

        textField.font = AppTextStyles.body.font
        textField.textColor = AppColors.textPrimary
        textField.tintColor = AppColors.primary
        textField.attributedPlaceholder = NSAttributedString(string: placeholder, attributes: [
            .foregroundColor: AppColors.textSecondary,
            .font: AppTextStyles.body.font,
        ])
        textField.keyboardType = keyboard
        textField.textContentType = contentType
        textField.returnKeyType = returnKey
        textField.autocapitalizationType = .none
        textField.autocorrectionType = .no
        textField.spellCheckingType = .no
        textField.isSecureTextEntry = isSecure
        textField.accessibilityIdentifier = accessibilityID
        textField.addAction(UIAction { [weak self] _ in
            guard let self else { return }
            self.onTextChange?(self.text)
        }, for: .editingChanged)
        textField.addAction(UIAction { [weak self] _ in self?.onReturn?() }, for: .editingDidEndOnExit)

        let eye = UIImage(named: "ic_eye") ?? UIImage(systemName: "eye")
        revealButton.setImage(eye?.withRenderingMode(.alwaysTemplate), for: .normal)
        revealButton.tintColor = AppColors.textSecondary
        revealButton.isHidden = !isSecure
        revealButton.accessibilityLabel = "Show password"
        revealButton.accessibilityIdentifier = accessibilityID + ".reveal"
        revealButton.addAction(UIAction { [weak self] _ in self?.toggleReveal() }, for: .touchUpInside)
        revealButton.setContentHuggingPriority(.required, for: .horizontal)

        errorLabel.accessibilityIdentifier = accessibilityID + ".error"
        errorLabel.isHidden = true

        container.backgroundColor = AppColors.surface
        container.layer.cornerRadius = AppRadius.button
        container.layer.cornerCurve = .continuous
        container.layer.borderWidth = 1

        let row = UIStackView(arrangedSubviews: [textField, revealButton])
        row.axis = .horizontal
        row.spacing = AppSpacing.s
        row.alignment = .fill
        container.addSubview(row)
        row.pin(to: container, insets: NSDirectionalEdgeInsets(top: 0, leading: AppSpacing.m, bottom: 0, trailing: AppSpacing.m))
        container.heightAnchor.constraint(equalToConstant: 48).isActive = true

        let column = UIStackView(arrangedSubviews: [container, errorLabel])
        column.axis = .vertical
        column.spacing = 6
        addSubview(column)
        column.pin(to: self)

        registerForTraitChanges([UITraitUserInterfaceStyle.self], action: #selector(applyState))
        applyState()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    @objc private func applyState() {
        // CGColor does not follow the theme, so it is resolved here and on every trait change.
        let borderColor = error == nil ? AppColors.border : AppColors.error
        container.layer.borderColor = borderColor.resolvedColor(with: traitCollection).cgColor
        errorLabel.text = error
        errorLabel.isHidden = error == nil
    }

    private func toggleReveal() {
        let current = textField.text
        textField.isSecureTextEntry.toggle()
        textField.text = current   // re-set so the caret and font stay correct after the toggle
        revealButton.accessibilityLabel = textField.isSecureTextEntry ? "Show password" : "Hide password"
    }
}
```

```swift
// File: DesignSystem/Components/ScrollStackView.swift
import UIKit

/// Vertical stack in a scroll view: the UIKit equivalent of `ScrollView { VStack { … }.padding() }`.
/// `install(in:)` pins it to the screen with the bottom on the keyboard layout guide, so focused
/// fields and the submit button stay visible while typing.
final class ScrollStackView: UIScrollView {
    let stack = UIStackView()

    init(spacing: CGFloat = AppSpacing.m,
         insets: NSDirectionalEdgeInsets = NSDirectionalEdgeInsets(top: AppSpacing.l, leading: AppSpacing.l,
                                                                   bottom: AppSpacing.l, trailing: AppSpacing.l)) {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        alwaysBounceVertical = true
        keyboardDismissMode = .interactive
        stack.axis = .vertical
        stack.spacing = spacing
        stack.alignment = .fill
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: contentLayoutGuide.topAnchor, constant: insets.top),
            stack.leadingAnchor.constraint(equalTo: contentLayoutGuide.leadingAnchor, constant: insets.leading),
            stack.trailingAnchor.constraint(equalTo: contentLayoutGuide.trailingAnchor, constant: -insets.trailing),
            stack.bottomAnchor.constraint(equalTo: contentLayoutGuide.bottomAnchor, constant: -insets.bottom),
            stack.widthAnchor.constraint(equalTo: frameLayoutGuide.widthAnchor, constant: -(insets.leading + insets.trailing)),
        ])
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    func addArrangedSubviews(_ views: [UIView]) {
        for view in views { stack.addArrangedSubview(view) }
    }

    func install(in parent: UIView) {
        parent.addSubview(self)
        NSLayoutConstraint.activate([
            topAnchor.constraint(equalTo: parent.topAnchor),   // content insets follow the safe area
            leadingAnchor.constraint(equalTo: parent.leadingAnchor),
            trailingAnchor.constraint(equalTo: parent.trailingAnchor),
            bottomAnchor.constraint(equalTo: parent.keyboardLayoutGuide.topAnchor),
        ])
    }
}
```

```swift
// File: DesignSystem/Components/GradientView.swift
import UIKit

/// A view whose backing layer is the gradient (resizes with Auto Layout, no frame code).
final class GradientView: UIView {
    override class var layerClass: AnyClass { CAGradientLayer.self }

    var gradient: GradientToken {
        didSet { applyGradient() }
    }

    init(gradient: GradientToken) {
        self.gradient = gradient
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        registerForTraitChanges([UITraitUserInterfaceStyle.self], action: #selector(applyGradient))
        applyGradient()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    @objc private func applyGradient() {
        guard let gradientLayer = layer as? CAGradientLayer else { return }
        gradient.apply(to: gradientLayer, traits: traitCollection)
    }
}
```

```swift
// File: DesignSystem/Components/ToastPresenter.swift
import UIKit

enum ToastStyle {
    case info, error
}

/// Transient message at the bottom of the window (HTML "snackbar"/"toast").
/// `ToastPresenter.show("Saved", in: view)`. Identifier: `toast.message`.
@MainActor
enum ToastPresenter {
    static func show(_ message: String, style: ToastStyle = .info, in view: UIView, duration: TimeInterval = 2.5) {
        let host: UIView = view.window ?? view
        for old in host.subviews where old is ToastView { old.removeFromSuperview() }

        let toast = ToastView(message: message, style: style)
        host.addSubview(toast)
        NSLayoutConstraint.activate([
            toast.centerXAnchor.constraint(equalTo: host.centerXAnchor),
            toast.leadingAnchor.constraint(greaterThanOrEqualTo: host.safeAreaLayoutGuide.leadingAnchor, constant: AppSpacing.m),
            toast.trailingAnchor.constraint(lessThanOrEqualTo: host.safeAreaLayoutGuide.trailingAnchor, constant: -AppSpacing.m),
            toast.bottomAnchor.constraint(equalTo: host.safeAreaLayoutGuide.bottomAnchor, constant: -AppSpacing.l),
        ])
        toast.alpha = 0
        toast.transform = CGAffineTransform(translationX: 0, y: 16)
        UIView.animate(withDuration: 0.25) {
            toast.alpha = 1
            toast.transform = .identity
        }
        UIAccessibility.post(notification: .announcement, argument: message)

        Task { @MainActor [weak toast] in
            try? await Task.sleep(for: .seconds(duration))
            guard let toast else { return }
            UIView.animate(withDuration: 0.25, animations: {
                toast.alpha = 0
            }, completion: { _ in
                toast.removeFromSuperview()
            })
        }
    }
}

private final class ToastView: UIView {
    init(message: String, style: ToastStyle) {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        backgroundColor = style == .error ? AppColors.error : AppColors.toastBackground
        layer.cornerRadius = AppRadius.button
        layer.cornerCurve = .continuous
        let label = AppLabel(message, style: AppTextStyles.caption, color: AppColors.onToast, alignment: .center)
        label.accessibilityIdentifier = "toast.message"
        addSubview(label)
        label.pin(to: self, insets: NSDirectionalEdgeInsets(top: AppSpacing.s + 4, leading: AppSpacing.m,
                                                             bottom: AppSpacing.s + 4, trailing: AppSpacing.m))
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }
}
```

```swift
// File: DesignSystem/Components/PlaceholderViewController.swift
import UIKit

/// Temporary stand-in for a screen or sheet that is not built yet (the samples use it for the
/// Transfer sheet). Delete it once every route has its real screen.
final class PlaceholderViewController: UIViewController {
    private let label: AppLabel

    init(text: String, accessibilityID: String) {
        label = AppLabel(text, style: AppTextStyles.title1, alignment: .center)
        super.init(nibName: nil, bundle: nil)
        label.accessibilityIdentifier = accessibilityID
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = AppColors.surface
        view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            label.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: AppSpacing.l),
        ])
    }
}
```

## 4. Navigation helpers and theme

```swift
// File: App/AppNavigationController.swift
import UIKit

/// The app's navigation controller. The bar is hidden because HTML designs draw their own headers
/// (set `isNavigationBarHidden = false` and style UINavigationBarAppearance if the design uses a
/// standard bar). Hiding the bar normally kills swipe-back; the delegate below restores it.
final class AppNavigationController: UINavigationController, UIGestureRecognizerDelegate {
    override func viewDidLoad() {
        super.viewDidLoad()
        isNavigationBarHidden = true
        interactivePopGestureRecognizer?.delegate = self
    }

    func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        viewControllers.count > 1   // never on the root (that freezes the stack)
    }
}
```

```swift
// File: Core/Extensions/UIViewController+Sheet.swift
import UIKit

extension UIViewController {
    /// Presents `controller` as a bottom sheet. `height` is the HTML sheet height in pt
    /// (measured without the home-indicator area); nil gives the system medium + large detents.
    func presentSheet(_ controller: UIViewController, height: CGFloat? = nil,
                      grabber: Bool = true, animated: Bool = true) {
        controller.modalPresentationStyle = .pageSheet
        if let sheet = controller.sheetPresentationController {
            if let height {
                let identifier = UISheetPresentationController.Detent.Identifier(rawValue: "design")
                sheet.detents = [.custom(identifier: identifier) { _ in height }]
            } else {
                sheet.detents = [.medium(), .large()]
            }
            sheet.prefersGrabberVisible = grabber
            sheet.preferredCornerRadius = AppRadius.sheet
        }
        present(controller, animated: animated)
    }
}
```

```swift
// File: App/ThemeStore.swift
import UIKit

enum AppTheme: String, CaseIterable {
    case system, light, dark

    var interfaceStyle: UIUserInterfaceStyle {
        switch self {
        case .system: return .unspecified
        case .light: return .light
        case .dark: return .dark
        }
    }
}

/// In-app light/dark switch. Applies `overrideUserInterfaceStyle` to the window, which re-resolves
/// every dynamic UIColor (and fires the components' trait-change registrations).
/// `-theme light|dark` overrides it for visual QA and UI tests.
@MainActor
final class ThemeStore {
    /// false when the HTML has no dark theme: the app then always renders light.
    static let supportsDarkMode = true

    private let defaults: UserDefaults
    private let key = "app.theme"
    private weak var window: UIWindow?

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    var theme: AppTheme {
        get {
            if !Self.supportsDarkMode { return .light }
            if let value = LaunchOptions.value(after: "-theme"), let forced = AppTheme(rawValue: value) { return forced }
            if LaunchOptions.isUITesting { return .system }
            return defaults.string(forKey: key).flatMap(AppTheme.init(rawValue:)) ?? .system
        }
        set {
            defaults.set(newValue.rawValue, forKey: key)
            apply()
        }
    }

    func attach(to window: UIWindow) {
        self.window = window
        apply()
    }

    private func apply() {
        window?.overrideUserInterfaceStyle = theme.interfaceStyle
    }
}
```

## 5. App entry

`AppDelegate.swift` replaces the file generated by `create_xcode_project.py --ui uikit` (same path).
`SceneDelegate.swift` is different per architecture and lives in that architecture's reference; it
always does the same five things: create the window, build the composition root
(`AppDependencies` / `AppContainer`), build the root navigation (router, coordinator or assembly),
apply `-start-route` in `#if DEBUG`, attach `ThemeStore`.

```swift
// File: App/AppDelegate.swift
import UIKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        FontRegistrar.registerAll()
        return true
    }

    /// Config/<Name>-Info.plist also names SceneDelegate; returning it in code keeps the window
    /// working even if that fragment is lost.
    func application(_ application: UIApplication,
                     configurationForConnecting connectingSceneSession: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let configuration = UISceneConfiguration(name: "Default Configuration",
                                                 sessionRole: connectingSceneSession.role)
        configuration.delegateClass = SceneDelegate.self
        return configuration
    }
}
```

## 6. Component previews

Every component and screen gets a `#Preview` (Xcode 15+ supports UIKit previews on iOS 17
targets). If the macro is not found in a UIKit-only file, add `import SwiftUI` to that file only.

```swift
// File: DesignSystem/Components/ComponentPreviews.swift
import UIKit

#Preview("Components") {
    let controller = UIViewController()
    controller.view.backgroundColor = AppColors.background
    let content = ScrollStackView(spacing: AppSpacing.m)
    content.install(in: controller.view)

    let errorField = AppTextField(placeholder: "Email", accessibilityID: "preview.email")
    errorField.text = "priya@"
    errorField.error = "Please enter a valid email"
    let loading = PrimaryButton(title: "Log in")
    loading.isLoading = true
    loading.isEnabled = false
    let disabled = PrimaryButton(title: "Log in")
    disabled.isEnabled = false

    content.addArrangedSubviews([
        AppLabel("Welcome back", style: AppTextStyles.title1),
        AppTextField(placeholder: "Email", keyboard: .emailAddress, accessibilityID: "preview.email2"),
        AppTextField(placeholder: "Password", isSecure: true, accessibilityID: "preview.password"),
        errorField,
        PrimaryButton(title: "Log in"),
        loading,
        disabled,
    ])
    return controller
}
```

## Foundation checklist

- [ ] Networking/storage/launch/validator files copied verbatim from the SwiftUI foundation.
- [ ] `AppColors` has a light **and** dark value per token (or `supportsDarkMode = false`).
- [ ] No `layer.borderColor`/`shadowColor`/gradient colours set once without a trait-change re-apply.
- [ ] `AppTextStyles` font names checked with `font_names.py`; a wrong name silently falls back.
- [ ] `FontRegistrar.registerAll()` in `AppDelegate`; `SceneDelegate` from the architecture reference.
- [ ] The app builds with zero errors before feature builders start.
