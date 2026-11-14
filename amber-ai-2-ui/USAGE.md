# Amber AI 2 UI: user guide

**Turn an HTML mobile design into mobile apps.** You give Claude an HTML prototype. It inspects every screen in a real browser and writes a UI/UX gap report, an API report and user stories. Then it builds the app for the platforms you choose, in the architecture you choose, with tests and a visual check against the design.

- Platforms: Native iOS (SwiftUI, UIKit) · Native Android (Jetpack Compose, KMP) · Cross-platform (Flutter, React Native)
- Output: one app per chosen platform, plus three reports
- Plugin id and commands: `amber-ai-2-ui` → `/amber-ai-2-ui:start`, `/amber-ai-2-ui:resume`, `/amber-ai-2-ui:status`

---

## 1. What it does

It works in phases and pauses at two approval gates:

1. **Setup questions:** platforms, an architecture for each, user stories, tests, API documentation, new or existing projects.
2. **Visual analysis:** opens the HTML in a browser, clicks every button, opens every sheet and form state, takes screenshots, measures exact colours, fonts and spacing, and extracts every icon. **Gate A:** you confirm the screen list.
3. **Requirements:** three documents, written once for all platforms.
   - **UI/UX gaps:** missing or confusing flows.
   - **API analysis:** non-working APIs and the UI-field-to-API mapping, or a proposed API spec if you have no docs.
   - **User stories:** generated, or yours validated.

   **Gate B:** you answer the open questions and approve.
4. **For each chosen platform, one after another:**
   - project setup
   - implementation, feature by feature
   - tests on a simulator or emulator
   - visual QA against the HTML
5. **Delivery:** a README and every document in one folder.

## 2. Platforms and architectures

The first setup question has **three sections**. Pick at most **one option per section** and at least one section in total. You can combine sections, for example SwiftUI + Jetpack Compose.

| Section | Options | Architectures offered |
|---|---|---|
| Native iOS | SwiftUI · UIKit | MVVM · MVVM-C · VIPER · Clean Architecture + MVVM |
| Native Android | Native Android (Jetpack Compose) · Android KMP (Compose Multiplatform, one Kotlin codebase for Android **and** iOS) | MVVM · MVI · Clean Architecture + MVVM |
| Cross-platform | Flutter · React Native | Flutter: BLoC · Riverpod · Provider (MVVM) · Clean + BLoC. React Native: Redux Toolkit · Zustand · MVVM (hooks) · Clean |

SwiftUI templates are fully build- and test-verified. Code for the other platforms is compiled for the first time when Claude builds your new project. Any template fix it needs is made then and logged.

## 3. What's in the zip

```
amber-mobile-tools/
├── README.md                          short install guide
├── USAGE.md                           this guide
├── .claude-plugin/marketplace.json    lets Claude Code install it
└── plugins/amber-ai-2-ui/
    ├── commands/   3     /amber-ai-2-ui:start, resume, status
    ├── agents/     7     specialists for each phase
    ├── skills/     7     playbooks + templates for 6 platforms
    └── scripts/   15     browser, project generators, assets, API, screenshots
```

## 4. Requirements

| You want to build | You need |
|---|---|
| Anything | Claude Code, Python 3, and Google Chrome (or Node.js for the Playwright browser) |
| iOS (SwiftUI, UIKit) or the iOS side of KMP/Flutter/React Native | a Mac with Xcode 16+ and an iPhone simulator |
| Android or KMP | JDK 17, the Android SDK and an emulator. Gradle downloads what it needs on the first build |
| Flutter | the Flutter SDK |
| React Native | Node.js 18+, CocoaPods, Maestro (for UI tests) |

Keep **10 GB or more of free disk space** when building Android, KMP, Flutter or React Native apps.

| Where you run it | What works |
|---|---|
| Claude desktop app (Mac) | everything |
| macOS Terminal | everything |
| Windows CMD | setup, analysis and the three documents. Android and Flutter builds may work; iOS cannot be built on Windows. Untested. |

## 5. Install

**Claude Code (one time)**
```bash
npm install -g @anthropic-ai/claude-code
```

**The plugin, on macOS (one time).** Unzip somewhere permanent, not Downloads, Desktop or Documents:
```bash
mkdir -p ~/ClaudePlugins
unzip ~/Downloads/amber-ai-2-ui-marketplace-2.0.0.zip -d ~/ClaudePlugins
claude plugin marketplace add ~/ClaudePlugins/amber-mobile-tools
claude plugin install amber-ai-2-ui@amber-mobile-tools
```

**The plugin, on Windows CMD.** Right-click the zip → **Extract All** → `C:\Users\<you>\ClaudePlugins`, then:
```cmd
claude plugin marketplace add "%USERPROFILE%\ClaudePlugins\amber-mobile-tools"
claude plugin install amber-ai-2-ui@amber-mobile-tools
```

**Upgrading from html-to-ios-app 1.x.** Unzip over the old folder, then:
```bash
claude plugin marketplace update amber-mobile-tools
claude plugin uninstall html-to-ios-app@amber-mobile-tools
claude plugin install amber-ai-2-ui@amber-mobile-tools
```

## 6. Run it

**In the Claude desktop app (Mac).** Code tab → new session → choose your project folder → type:
```
/amber-ai-2-ui:start ./design/index.html
```

**In macOS Terminal**
```bash
cd ~/Projects/MyApp
claude
```
then `/amber-ai-2-ui:start ./design/index.html`

**In Windows CMD**
```cmd
cd %USERPROFILE%\Projects\MyApp
claude
```
then `/amber-ai-2-ui:start .\design\index.html`

You can pass more inputs up front:
```
/amber-ai-2-ui:start ./design/index.html --api ./openapi.json --stories ./stories.docx
```

Steps:
1. Answer the setup questions (section 7) and confirm the summary.
2. **Gate A:** open `GeneratedMobileApp/HTML_Analysis/Screenshots` and check that every screen is there.
3. **Gate B:** read the three documents, answer the open questions, approve.
4. Claude builds, tests and visually checks each chosen platform in turn.
5. Open the result. Xcode: `Application/ios-swiftui/<App>.xcodeproj`. Android: open `Application/android-compose` in Android Studio. Flutter and React Native: their folders under `Application/`.

If it stops partway, start a new session in the same folder and run `/amber-ai-2-ui:resume`. `/amber-ai-2-ui:status` shows progress.

## 7. Setup questions it asks

| # | Question | Options |
|---|---|---|
| 1 | Native iOS | SwiftUI · UIKit · No native iOS app |
| 2 | Native Android | Native Android (Jetpack Compose) · Android KMP (Compose Multiplatform) · No native Android app |
| 3 | Cross-platform | Flutter · React Native · No cross-platform app |
| 4 | Architecture (once per chosen platform) | the options from section 2 |
| 5 | User stories | I have them (validate) · Generate from the design · I have some, fill the gaps |
| 6 | Test cases | Unit + UI · Unit only · UI only · No tests |
| 7 | API documentation | I have API docs · No docs, use mock data and propose an API |
| 8 | Project | Create new projects · Add to my existing project(s) |
| 9 | Approval gates | Pause after each phase (recommended) · Run end to end |
| 10 | iOS test framework (if tests + iOS) | XCTest + XCUITest · Swift Testing + XCUITest |
| 11 | Live API testing (if API docs) | Read-only GET calls · Documents only · Full incl. POST/PUT/DELETE on a test server |
| 12 | Downloads (if Android, KMP, Flutter or RN) | Allow downloads when building · Ask me before each download |

It then asks for any missing paths, the app name and one app id (for example `com.example.myapp`, used as the iOS bundle id and the Android package), and the test-server address. **API passwords and tokens are never typed into the chat:** put them in an environment variable or a local file and give Claude only its name or path.

## 8. What you get

```
GeneratedMobileApp/
├── Application/
│   ├── ios-swiftui/ · ios-uikit/ · android-compose/ · android-kmp/ · flutter/ · react-native/   (the ones you chose)
├── HTML_Analysis/        screenshots, measurements, icons, fonts, mock data
├── Documentation/
│   ├── UI_UX_Gap_Analysis.md · API_Analysis_Report.md (or Proposed_API_Specification.md) · User_Stories.md
│   ├── Navigation_Flow.md · Design_System.md · Asset_Mapping.md · Screen_Specifications.md
│   └── <platform>/ Test_Report.md · Visual_Comparison.md · Template_Fixes.md
├── .html2app/state.json  progress, used by resume
└── README.md
```

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `/amber-ai-2-ui:` shows nothing | Start a new session; plugins load at session start. Check that the install succeeded. |
| Old `/html-to-ios-app:` commands still show | Uninstall `html-to-ios-app@amber-mobile-tools` (section 5). |
| "Operation not permitted" on Desktop folders | macOS privacy blocked the shell. Move the project to `~/Projects`, or allow the folder when Claude asks. |
| Playwright browser fails to connect | On a Mac with Chrome installed, nothing to do: the plugin falls back to Chrome. |
| Android/KMP build fails downloading | Check free disk space (10 GB+) and the network. Gradle needs its distribution and libraries. |
| Flutter/RN build fails on first run | Expected occasionally: those templates compile for the first time in your project. Claude fixes them and logs the fix in `Documentation/<platform>/Template_Fixes.md`. |
| Simulator/emulator tests fail to start | Rerun once. Device start-up failures are reported as infrastructure, not test failures. |
