# Phase 1 document templates

Fill every section. Write "None found" rather than deleting a section.

---

## Screen_Inventory.md

```markdown
# Screen inventory — <App name>

Source: <entry point(s)> · Viewport: 393×852 · Inspected: <date> · Browser tool: <Playwright MCP / …>

| ID | Screen / state | Group | Purpose | Reached by | Screenshots | Status |
|----|----------------|-------|---------|------------|-------------|--------|
| S01 | Splash | Onboarding | Brand intro, auto-advances after 2 s | App launch | [01](../HTML_Analysis/Screenshots/Onboarding/01_splash__initial.png) | ✅ reachable |
| S02 | Login | Login | Email + password sign-in | S01 auto, "Log out" in S14 | [02a](…) [02b](…) | ✅ reachable |
| S02.e1 | Login — validation errors | Login | Empty / invalid email | Tap "Log in" with empty fields | [02c](…) | ✅ reachable |
| M01 | Transfer bottom sheet | Modals | Choose transfer type | "Transfer" on S05 | [m01](…) | ✅ reachable |
| S09 | Rewards | Other | — | No UI path; shown via JS | [09](…) | ⚠️ only via JS |

Totals: N screens, N overlays, N states, N screenshots.
Static pre-pass candidates not inspected: <list with reason, or "none">.
```

---

## Navigation_Flow.md

````markdown
# Navigation flow

```mermaid
flowchart TD
  S01[Splash] -->|auto 2s| S02[Login]
  S02 -->|Log in valid| S05[Home]
  S02 -->|Log in invalid| S02e1[Login: errors]
  S02 -->|Forgot password| S03[Forgot password]
  S05 -.->|Transfer, sheet| M01([Transfer sheet])
  M01 -.->|close / backdrop| S05
  S05 ===|tab| S10[Cards]
```

Legend: `-->` push · `-.->` modal/sheet · `===` tab switch · `([ ])` overlay.

## Interactions

| Screen | Element | Type | Action | Expected result | Destination / state | Verified |
|---|---|---|---|---|---|---|
| Login | "Log in" button | Primary button | Tap, valid input | Navigates | Home (S05) | ✅ |
| Login | "Log in" button | Primary button | Tap, empty input | Inline errors under both fields | S02.e1 | ✅ |
| Home | Bell icon | Icon button | Tap | Nothing happens | — | ✅ (dead end → UX gap) |

## Back navigation
| Screen | Back control | Goes to | Notes |

## Broken / dead / JS-only
- …
````

---

## Design_System.md

```markdown
# Design system (measured from the rendered HTML)

## Colours
| Token | Hex | Alpha | CSS source | Used for |
|---|---|---|---|---|
| primary | #1A73E8 | 1 | --primary | Primary buttons, links, active tab |
| textPrimary | #1F2937 | 1 | body color | Body and titles |

### Gradients
| Token | Type | Angle | Stops | Used on |
| balanceCard | linear | 135° | #1A73E8 0%, #6C5CE7 100% | Home balance card |

## Typography
Font files: Inter-Regular.ttf (400), Inter-SemiBold.ttf (600). Source: Google Fonts (download needs approval).

| Style | Family | Size | Weight | Line height | Letter spacing | Transform | Used for |
|---|---|---|---|---|---|---|---|
| title1 | Inter | 28 | 600 | 34 | -0.2 | none | Screen titles |

## Spacing scale · Radius scale · Elevation
| Token | Value | Examples |

## Components
### Primary button
height 48 · radius 8 · bg primary · text button style #FFFFFF · padding 0 16 · full width minus 24+24
States: default / pressed (#1557B0) / disabled (opacity .4) / loading (spinner, label hidden)
(Repeat for every component found.)
```

---

## Asset_Mapping.md

```markdown
# Asset mapping

| Asset | Original source | Type | Size / viewBox | Render | Screens → components | Notes |
|---|---|---|---|---|---|---|
| ic_eye.svg | index.html inline svg #3 (#eye-icon) | SVG | 0 0 24 24 | template | Login → password field trailing icon | |
| logo_primary.png | img/logo.png | PNG | 120×40 px | original | Splash, Login header | 1x only: ask for @2x/@3x |

## By screen
### Login
- logo_primary.png: header
- ic_eye.svg: password visibility toggle

## Fonts
| Family | Weights | Files | Status |

## Missing / substituted
| Needed for | Reason | Substitute used |
```

---

## Screen_Specifications.md (one section per screen)

```markdown
## S02 Login

Screenshots: 02_login__initial.png, 02_login__errors.png
Purpose: …
Layout hierarchy:
- SafeArea (top inset 59 pt on iPhone 16 Pro)
  - VStack(spacing 24) padding 24
    - Logo 120×40, centered
    - Title "Welcome back" (title1, textPrimary)
    - TextField email (component: textField)
    - SecureField password + ic_eye trailing
    - Primary button "Log in", full width, 48 h
  - Footer pinned to bottom: "Don't have an account? Sign up"
Colours / typography / spacing: …
Assets: logo_primary.png, ic_eye.svg
Scroll: vertical, content height 910 at 852 viewport; footer is position: fixed
Interactive elements: (table: element → action → result)
Validation: email required, email format; password ≥ 8. Messages verbatim: "Please enter a valid email"
Dynamic data fields (from API or user input, not static copy):
| Field | Example in design | Source guess |
| user.firstName | "Hi, Priya" | GET /profile |
```
