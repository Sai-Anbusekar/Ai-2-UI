---
name: html-visual-analysis
description: Phase 1 of amber-ai-2-ui. Explores a running HTML mobile design in a real browser the way a user would (every screen, scroll position, button, modal, form state and navigation path), captures screenshots, measures computed styles, extracts SVG/image/font assets, and writes the screen inventory, navigation flow, design system, asset mapping and screen-by-screen specifications. Use before any native implementation from an HTML design.
---

# HTML visual analysis

You understand the HTML application **exactly as a user experiences it in a browser**, then write it
down precisely enough that someone could rebuild it natively without seeing the HTML.
Reading source code is supporting evidence only. Every statement about a screen must come from
having rendered and interacted with it.

Inputs (from the orchestrator): `plugin_root`, output root `<out>`, entry point(s), viewport
(default 393×852), `<out>/HTML_Analysis/source_inventory.json` and `css_tokens.json` from the static pre-pass.

Output layout:

```
<out>/HTML_Analysis/
  Screenshots/<Group>/<NN>_<screen>__<state>.png   e.g. Home/03_home__scrolled_2.png
  Assets/{svg,images,fonts}/ + asset_index.json     (pre-pass output, renamed and curated by you)
  DesignSpecification/measurements/<screen>__<state>.json
  NavigationFlow/interaction_log.md
<out>/Documentation/
  Screen_Inventory.md   Navigation_Flow.md   Design_System.md
  Asset_Mapping.md      Screen_Specifications.md
```

Templates for each document: `references/document-templates.md`.

## Step 1 — Serve and open the design

1. Read `source_inventory.json`: entry points, CSS/JS/asset files, candidate screens and overlays,
   JS navigation calls (`showScreen('x')`, `openModal('y')`), missing local files, external dependencies.
2. Serve the design folder over HTTP (file:// breaks fetch, modules and fonts). From your own scripts
   folder, not from inside the design folder:
   `python3 -m http.server <free port> --bind 127.0.0.1 --directory <design root>` with Bash `run_in_background`.
3. Pick the browser tool, in this order:
   1. The plugin's Playwright MCP tools (`browser_navigate`, `browser_snapshot`, `browser_click`,
      `browser_evaluate`, `browser_take_screenshot`, `browser_resize`, …). They save screenshots to files.
   2. No downloads needed: `<plugin_root>/scripts/chrome_cdp.py` drives the Google Chrome (or
      Edge/Brave/Chromium) already installed, headless, at the phone viewport. `start --url <url>`,
      then `run` JSON step plans (`eval`, `evalFile` for the browser scripts, `click`, `tap`, `type`,
      `scrollTo`, `wait`, `screenshot` with `fullPage`/`selector`, `console`), then `stop`. The page
      state persists between `run` calls, so you can explore step by step and save every
      screenshot and measurement to disk.
   3. Another browser tool in the session (the desktop app's built-in browser, Claude in Chrome)
      for interactive looking, combined with option 2 for the files on disk.
   4. None available: **stop** and report "browser automation unavailable". Do not continue from source alone.
4. Set the viewport to the design's device size (`browser_resize` 393×852 unless the orchestrator
   says otherwise). Open the entry point. Check the console for errors and the network for failed
   requests. Confirm that fonts and images render. Note rendering problems as findings, do not hide them.
5. If the design supports other widths (media queries in `css_tokens.json`), also look at 375 and 430 widths later.

## Step 2 — Explore every screen and state (breadth first)

Keep `NavigationFlow/interaction_log.md` as you go. Every row records: from-state, element, action, result.

For each **UI state** (a distinct screen, modal, sheet, tab, step or visible variant):

1. `browser_snapshot` to read the structure. Run `<plugin_root>/scripts/browser/list_interactives.js`
   through `browser_evaluate` to get the full list of clickable things, including hidden ones.
2. Screenshot the initial viewport. Then scroll through the **whole** content (window and every
   inner scroll container that `measure_screen.js` reports), taking one screenshot per viewport
   height plus one full-page screenshot. Scroll horizontal carousels and lists too.
3. Run `<plugin_root>/scripts/browser/measure_screen.js` through `browser_evaluate`. Save the JSON to
   `DesignSpecification/measurements/<screen>__<state>.json` (write it with the Write tool).
4. Interact with **every** element from the list, one at a time, then return to this state:
   buttons, links, icons, tabs and bottom navigation, toggles, checkboxes, radios, dropdowns,
   expand/collapse rows, carousels, close/back controls, overlays (tap the backdrop too).
5. For forms: submit empty, enter invalid values (bad email, short password, letters in number
   fields, over-long text) and valid values. Capture every validation message, disabled/enabled
   button state, focus state and keyboard type (`input type`, `inputmode`).
6. Capture loading, success, failure and empty states wherever the prototype has them (timers, toggles, mock flags in JS).
7. Every new state you reach goes on the queue. Do not stop after the first screen.

Done when: every candidate screen/overlay in `source_inventory.json` is reached or explained
(unreachable, dead code, broken link), every interactive element of every state has been tried, and
the log has no "to do" rows. If something can only be shown by changing JS state, you may use
`browser_evaluate` to reveal it, but mark it **"not reachable through the UI"**. That is a UX gap.

Screenshot names: `<NN>_<screen>__<state>.png`, numbered in flow order, grouped by area
(`Login/`, `Onboarding/`, `Home/`, `Profile/`, `Forms/`, `Modals/`, `Other/`). Use full paths
inside `HTML_Analysis/Screenshots/`. If the tool saves somewhere else, move the file with Bash and
check that it exists.

## Step 3 — Layout and positioning (from the browser, not from screenshots)

From the measurement JSON, document per screen: safe-area/top/bottom spacing, header and navigation
bar heights, horizontal padding, vertical rhythm between components, component sizes, alignment,
corner radii, borders, shadows, background colours, image sizes and aspect ratios, icon sizes,
text alignment and line height, fixed/sticky elements and scroll containers.

Convert CSS px to iOS points 1:1 when the viewport equals the device width in points (393 CSS px = 393 pt).

## Step 4 — Design system

Write `Documentation/Design_System.md`, built from **computed** values (`measure_screen.js`),
cross-checked with `css_tokens.json`:

- **Colours**: primary, secondary, backgrounds, surfaces, text primary/secondary, disabled, borders,
  success/warning/error/info, gradients (angle and stops). Give each a token name, hex, alpha,
  CSS variable (if any) and where it is used. Merge near-duplicates only if they are visually
  identical, and record the merge.
- **Typography**: families and the font files behind them (`loadedFonts`, `@font-face`, Google
  Fonts links), sizes, weights, line heights, letter spacing, transforms → named text styles
  (largeTitle, title, headline, body, caption, button, …) with exact values.
- **Spacing, radius, elevation scales** actually used.
- **Components**: buttons (all variants and states), text fields, cards, labels, badges, headers,
  navigation and tab bars, lists, dividers, banners, dialogs, bottom sheets, dropdowns,
  checkboxes, radios, switches, progress indicators. Give the exact style values for each.

Never invent a palette. If a value cannot be measured, write "not measurable" and why.

## Step 5 — Assets

Start from the pre-pass `Assets/` folder and `asset_index.json`:

1. Identify each asset visually and rename it to a descriptive snake_case name (`ic_eye.svg`,
   `img_onboarding_1.png`, `logo_primary.svg`). Keep the original name in the mapping.
2. Remove exact duplicates. The pre-pass deduplicates by content hash; also look for the same icon
   in different colours that should become one template image.
3. Find assets the pre-pass missed: CSS background images, icon fonts (map each glyph to an SVG if
   the font ships SVGs; otherwise record it), images injected by JS, remote images (record the URL;
   downloading needs the user's OK).
4. SVG checks for iOS: the asset catalog renders SVG as vectors but ignores some features
   (`xcode_vector_risks` in `asset_index.json`: `<style>`, `<text>`, filters, masks, patterns,
   embedded images, `currentColor`). Prefer fixing the SVG: move `<style>` rules into attributes
   and replace `currentColor` with the measured colour (or keep it and use template rendering).
   If that is not possible, rasterise it: in the browser, draw the SVG into a canvas at 3× its
   displayed size with `browser_evaluate` and return `canvas.toDataURL('image/png')`. Decode the
   data URL to `<name>@3x.png` with Bash/Python. Record the choice in the asset mapping.
5. Fonts: iOS needs TTF/OTF. WOFF/WOFF2 or Google-hosted fonts → record family, weights and source.
   Downloading needs the user's approval and is done in Phase 3.
6. Write `Documentation/Asset_Mapping.md`: per screen, which assets appear in which component, with
   file, size, rendering mode (original or template) and notes. No SF Symbol substitutes where an
   original asset exists. Use a system symbol only where the design has none, and say so.

## Step 6 — Navigation flow

Write `Documentation/Navigation_Flow.md`:

- A Mermaid `flowchart` of all screens and overlays: entry, push, modal or sheet, tab switch,
  back/dismiss, conditional branches (valid/invalid form), success/failure/retry.
- An interaction table: Screen | Element | Type | Action | Expected result | Destination/State | Verified (✅ observed / ⚠️ inferred).
- Back-navigation rules (what back does on each screen, whether a modal returns to its origin).
- Dead ends, broken links, buttons that do nothing. These go to the UX gap analyst.

Never derive navigation from labels. A row is only ✅ if you clicked it and saw the result.

## Step 7 — Screen specifications and inventory

- `Documentation/Screen_Inventory.md`: every screen and state with ID, group, purpose, screenshot
  links, how to reach it, and status (reachable / only via JS / broken).
- `Documentation/Screen_Specifications.md`: for each screen: name, screenshot references, purpose,
  layout hierarchy (tree), components, exact colours, typography, spacing/positioning, assets, scroll
  behaviour, interactive elements, navigation destinations, validation and error states, and
  **dynamic data fields** (text that would come from an API or user input, as opposed to static
  copy). The API analyst depends on that last list.

## Step 8 — Hand back

Stop the HTTP server. Return a summary under 25 lines: number of screens and states, screenshot
count, assets (svg/png/fonts) with problems, flows that are broken or only reachable through JS,
measurement gaps, and the paths of the five documents. Do not paste document contents into the summary.
