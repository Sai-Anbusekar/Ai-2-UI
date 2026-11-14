# Amber mobile tools: Claude Code plugin marketplace

| Plugin | Version | What it does |
|---|---|---|
| [**Amber AI 2 UI**](plugins/amber-ai-2-ui/README.md) (`amber-ai-2-ui`) | 2.0.0 | Turns an HTML mobile design into apps for Native iOS (SwiftUI/UIKit), Native Android (Jetpack Compose/KMP) and cross-platform (Flutter/React Native), in your chosen architecture. Also writes a UI/UX gap report, an API report or proposed API spec, user stories, tests and visual QA. |

## Install

1. Unzip `amber-ai-2-ui-marketplace-2.0.0.zip` somewhere permanent, for example `~/ClaudePlugins/amber-mobile-tools`.
   Avoid Downloads, Desktop and Documents, where macOS privacy prompts can block Claude.
2. Run:
   ```bash
   claude plugin marketplace add ~/ClaudePlugins/amber-mobile-tools
   claude plugin install amber-ai-2-ui@amber-mobile-tools
   ```
   Or, inside a Claude Code session, `/plugin marketplace add …` and `/plugin install …`.
3. Start a **new** Claude Code session and type `/amber-ai-2-ui:` to check that it loaded.

**Upgrading from html-to-ios-app 1.x:** unzip over the old folder, then:
```bash
claude plugin marketplace update amber-mobile-tools
claude plugin uninstall html-to-ios-app@amber-mobile-tools
claude plugin install amber-ai-2-ui@amber-mobile-tools
```

## Use

```
/amber-ai-2-ui:start ./design/index.html
```

Full step-by-step guide for the desktop app, macOS Terminal and Windows CMD: [USAGE.md](USAGE.md).
Pipeline, outputs and safety rules: [plugins/amber-ai-2-ui/README.md](plugins/amber-ai-2-ui/README.md).
