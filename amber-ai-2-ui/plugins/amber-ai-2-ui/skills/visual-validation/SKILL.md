---
name: visual-validation
description: Phase 6 of Amber AI 2 UI, run per platform target. Runs the app on an iOS simulator or Android emulator, captures every screen and state, compares each against the HTML reference screenshots (alignment, spacing, sizes, colours, typography, icons, images, safe areas, scroll, modals, transitions), fixes differences and repeats, then writes Visual_Comparison.md. Use after implementation; a successful build alone never counts as done.
---

# Visual validation

Inputs: `state.json` (simulator UDID, bundle id), `Documentation/Screen_Inventory.md`,
`Navigation_Flow.md`, `Design_System.md`, `HTML_Analysis/Screenshots/`, measurements, the app.

## Platform targets

The comparison method (section 2), the fix loop (section 3) and the report (section 4) are the same for every
target. Capture differs:

| Target | Device | Capture |
|---|---|---|
| `ios-swiftui`, `ios-uikit` | iPhone simulator (UDID) | `scripts/capture_sim_screens.py` with `-start-route` (section 1) |
| `android-compose` | Android emulator (AVD) | `scripts/platforms/android-compose/capture_screens.py` (intent extra `start_route`) |
| `android-kmp` | both | Android: the android-compose capture script; iOS: `capture_sim_screens.py` |
| `flutter`, `react-native` | both | as described in the target's `PLATFORM.md` |

Pick an emulator/simulator whose screen width in dp/pt equals the HTML viewport width (393) so the
pairs line up. Otherwise the capture scripts scale to `--width 393`. Results go to
`Documentation/<target id>/Visual_Comparison.md` and `<out>/Visual_QA/<target id>/round_<n>/`.

## 1. Build and capture

1. Build for the simulator and locate the .app:
   `xcodebuild -project <p> -scheme <Name> -destination 'id=<UDID>' -derivedDataPath <out>/.build build`
   → `<out>/.build/Build/Products/Debug-iphonesimulator/<Name>.app`
2. Write `<out>/Visual_QA/routes.json`: one entry per screen/state in the inventory, with its
   `-start-route` value, extra launch args (mock scenarios for empty/error states), and the matching
   HTML screenshot path.
3. Capture:
   `python3 <plugin_root>/scripts/capture_sim_screens.py --udid <UDID> --bundle-id <id> --app <.app> --routes <out>/Visual_QA/routes.json --out <out>/Visual_QA/round_<n> --root <out>`
   Screenshots are scaled to the HTML viewport width (393) so the pairs line up.
   `comparison.html` shows each pair side by side for the user.
4. States the launch route cannot reach directly (scrolled positions, open sheets, validation
   errors, keyboard) are captured with an XCUITest "screenshot tour" in the UI-test target:
   navigate with identifiers, then `let a = XCTAttachment(screenshot: app.screenshot()); a.name = "<NN>_<screen>__<state>"; a.lifetime = .keepAlways; add(a)`.
   Run it with `-resultBundlePath`, then export with
   `xcrun xcresulttool export attachments --path <x.xcresult> --output-path <out>/Visual_QA/round_<n>/tour`.
   No UI-test target in a project this plugin created? Re-run `create_xcode_project.py` with the same
   name and bundle id plus `--ui-tests --force`. It rewrites only the project file; sources are never touched.
5. If the session has an iOS Simulator tool (for example the desktop app's simulator panel), you may
   use it for interactive checks too. The screenshot files above remain the record.

## 2. Compare (per pair, by looking at both images)

Open the HTML and native screenshots of each pair with the Read tool and compare region by region,
top to bottom. Check against the measurement JSON when unsure. Look at:

header position and height · safe-area handling · horizontal padding · vertical spacing between
blocks · component width/height · corner radii · borders · shadows · background and text colours ·
gradients (direction, stops) · font family, size and **weight** · line height and wrapping ·
truncation · letter spacing · icon choice, size, colour and alignment · image cropping and aspect
ratio · bottom navigation/tab bar · sticky/fixed elements · scroll content length · modal/sheet
height and corner radius · dimmed backdrop · button states.

Also step through the flow once (tap path from `Navigation_Flow.md`): transitions (push vs modal),
back behaviour and sheet dismissal must match the HTML.

Record each difference: screen · region · HTML value · native value · severity
(`High` visible at a glance / `Medium` noticeable side by side / `Low` within 1–2 pt or an
anti-aliasing difference) · cause · fix.

## 3. Fix and repeat

Fix High and Medium differences in code (tokens and components first: one token fix often cleans
several screens), rebuild, recapture into `round_<n+1>`, compare again. At most 3 rounds per
screen. Expected, unfixable platform differences (status bar, home indicator, system font hinting,
keyboard appearance) are documented, not chased.

## 4. Visual_Comparison.md

```markdown
# Visual comparison — HTML vs native
Device: iPhone 16 Pro simulator (393×852 pt) · HTML viewport 393×852 · Rounds: 3
Side-by-side page: Visual_QA/round_3/comparison.html

## Summary
| Screen/state | Round 1 issues | Fixed | Remaining | Status |
|---|---|---|---|---|
| Login initial | 4 | 4 | 0 | ✅ match |
| Home scrolled | 3 | 2 | 1 (Low) | ✅ acceptable |

## Remaining differences
| Screen | Region | HTML | Native | Severity | Reason not fixed |

## Platform differences (expected)
## Fixes applied (token/component/screen level)
```

Link the HTML/native screenshot pair for every screen. Never write "matches" for a screen you did not capture.
