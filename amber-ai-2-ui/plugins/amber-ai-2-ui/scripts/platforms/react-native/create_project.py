#!/usr/bin/env python3
"""Create (or prepare) a bare React Native CLI project and overlay the amber-ai-2-ui structure.

Step 1, no package.json in --dir yet: prints the exact `@react-native-community/cli init`
command (a download, so the user must agree first) and exits with code 3. With
--allow-network it runs that command itself and continues with step 2.

Step 2, package.json present: overlays, offline and idempotently,
  - package.json: pinned dependencies/devDependencies for --arch merged in (existing
    versions are kept and reported unless --update-pins), extra npm scripts;
  - tsconfig.json paths (@/* -> src/*, @assets/* -> assets/*);
  - babel.config.js (module-resolver), metro.config.js (SVG transformer),
    jest.config.js: replaced only while they are still the untouched template,
    otherwise a merge note is printed;
  - react-native.config.js (fonts), jest.setup.js, __mocks__/svgMock.js;
  - src/ folder scaffold for the architecture and features, shared foundation code and the
    Login -> Home sample taken from the plugin's react-native references (skip the sample
    with --no-sample), __tests__ and Maestro e2e samples, src/mockdata + generated index.ts,
    assets/fonts, assets/icons;
  - App.tsx: replaced only while it is the template's default screen;
  - launch-argument bridge: patches ios/<Name>/AppDelegate.swift and MainActivity.kt
    (idempotent, marked AmberLaunchArgs) and adds AmberLaunchArgs.kt (--skip-native-patch to skip).
Existing user files are never overwritten.

Usage:
  python3 create_project.py --name ShopApp --bundle-id com.example.shop --dir <out>/Application/ShopApp \
      --arch redux-toolkit|zustand|mvvm-hooks|clean [--features "Login,Home"] [--rn-version 0.84.0] \
      [--allow-network] [--no-sample] [--update-pins] [--skip-native-patch] [--dry-run]

Exit codes: 0 done, 3 project must be created first (command printed), 1 error.
Python 3.9+, stdlib only. Never runs npm install or pod install.
"""
import argparse
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REFS = os.path.join(PLUGIN_ROOT, "skills", "architecture-patterns", "references", "react-native")

CLI_VERSION = "20.1.3"
DEFAULT_RN = "0.84.0"

# Pins cross-checked against a working RN 0.84.0 lockfile and the local npm cache.
PINS = {
    "0.84.0": {
        "react": "19.2.3",
        "deps": {
            "@react-navigation/native": "7.3.3",
            "@react-navigation/native-stack": "7.17.5",
            "@react-navigation/bottom-tabs": "7.18.2",
            "react-native-screens": "4.25.2",
            "react-native-safe-area-context": "5.8.0",
            "react-native-svg": "15.15.5",
            "react-native-keychain": "10.0.0",
            "@react-native-async-storage/async-storage": "2.2.0",
        },
        "arch": {
            "redux-toolkit": {"@reduxjs/toolkit": "2.8.2", "react-redux": "9.2.0"},
            "zustand": {"zustand": "5.0.14"},
            "mvvm-hooks": {},
            "clean": {},
        },
        "dev": {
            "react-native-svg-transformer": "1.5.3",
            "@testing-library/react-native": "13.3.3",
            "babel-plugin-module-resolver": "5.0.2",
            "react-native-asset": "2.3.0",
        },
        # Only added when the template does not already define them.
        "dev_if_missing": {"jest": "29.7.0", "typescript": "5.9.3"},
    }
}

SCRIPTS = {
    "typecheck": "tsc --noEmit",
    "assets:link": "react-native-asset",
    "e2e": "maestro test e2e",
}

ARCHS = ("redux-toolkit", "zustand", "mvvm-hooks", "clean")

COMMON_DIRS = [
    "src/app", "src/core/network", "src/core/storage", "src/core/utils",
    "src/design-system/theme", "src/design-system/components", "src/navigation",
    "src/mockdata", "src/types", "assets/fonts", "assets/icons", "assets/images",
    "__tests__/doubles", "e2e",
]

LAYOUTS = {
    "redux-toolkit": {
        "shared": ["src/core/network/services", "src/features/session"],
        "feature_root": "src/features",
        "feature": ["screens", "components", "state"],
        "rules": [
            "One store from makeStore(extra); services reach thunks as `extra` (ThunkExtra).",
            "Slices own async/server and cross-screen state; raw form input stays in the screen's useState.",
            "Thunks validate and call services, return typed rejectWithValue payloads, never navigate.",
            "Screens use useAppSelector/useAppDispatch and navigate on the thunk result.",
        ],
    },
    "zustand": {
        "shared": ["src/core/network/services", "src/features/session"],
        "feature_root": "src/features",
        "feature": ["screens", "components", "store"],
        "rules": [
            "One vanilla store per screen instance: create<Feature>Store(deps), created once with useState(() => ...).",
            "Global create() stores only for app-wide state (session, cart); reset them in tests.",
            "Store actions validate and call injected services; they never navigate.",
            "Select primitives or use useShallow; services come from useDependencies().",
        ],
    },
    "mvvm-hooks": {
        "shared": ["src/core/network/services"],
        "feature_root": "src/features",
        "feature": ["screens", "components", "viewmodels", "models"],
        "rules": [
            "Screens render and bind; use<Feature>ViewModel(deps) owns state and intents.",
            "View-model hooks receive services and outcome callbacks as parameters (no context, no navigation inside).",
            "Callbacks returned from view models are stable (useCallback); every await is in try/catch/finally.",
        ],
    },
    "clean": {
        "shared": [
            "src/di", "src/domain/entities", "src/domain/errors", "src/domain/repositories",
            "src/domain/usecases", "src/data/dtos", "src/data/mappers", "src/data/remote",
            "src/data/repositories",
        ],
        "feature_root": "src/presentation",
        "feature": ["screens", "components", "viewmodels"],
        "rules": [
            "Dependency rule: presentation -> domain <- data. domain imports no React, React Native, data or core.",
            "data implements domain repository interfaces; DTOs mirror the API JSON; mappers convert DTO -> entity.",
            "Repositories map ApiError to DomainError; presentation never sees transport types.",
            "View-model hooks depend on use-case interfaces received as parameters; only di/container.ts builds data classes.",
        ],
    },
}

# Which reference files feed which architecture (later files win for the same path).
SOURCES = {
    "redux-toolkit": [("shared-foundation.md", None), ("redux-toolkit.md", None)],
    "zustand": [("shared-foundation.md", None), ("redux-toolkit.md", {"__tests__/doubles/FakeAuthService.ts"}),
                ("zustand.md", None)],
    "mvvm-hooks": [("shared-foundation.md", None), ("redux-toolkit.md", {"__tests__/doubles/FakeAuthService.ts"}),
                   ("zustand.md", {"__tests__/doubles/testDependencies.ts"}), ("mvvm-hooks.md", None)],
    "clean": [("shared-foundation.md", None), ("clean.md", None)],
}

# Handled separately: config files (template detection) and the generated mock index.
CONFIG_FILES = {"jest.config.js", "babel.config.js", "metro.config.js", "App.tsx", "src/mockdata/index.ts"}

SAMPLE_PREFIXES = (
    "src/features/", "src/presentation/", "src/domain/", "src/data/", "src/di/", "src/navigation/",
    "src/core/network/services/", "__tests__/features/", "__tests__/domain/", "__tests__/data/",
    "__tests__/presentation/", "e2e/",
)
SAMPLE_FILES = {
    "src/app/App.tsx", "src/app/AppProviders.tsx", "src/app/dependencies.ts", "src/app/DependenciesContext.tsx",
    "src/app/store.ts", "src/app/hooks.ts", "src/app/thunkTypes.ts", "__tests__/core/mockDataContract.test.ts",
    "__tests__/app/appFlow.test.tsx",
    "__tests__/doubles/FakeAuthService.ts", "__tests__/doubles/FakeAuthRepository.ts",
    "__tests__/doubles/testDependencies.ts",
}

SAMPLE_MOCKS = {
    "auth_login.json": {"accessToken": "mock-token", "user": {"id": "u_1", "firstName": "Priya"}},
    "auth_login__invalid_credentials.json": {
        "__httpStatus": 401, "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect"},
}

EYE_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" '
           'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
           '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>\n')

BABEL_CONFIG = r"""module.exports = {
  presets: ['module:@react-native/babel-preset'],
  plugins: [
    [
      'module-resolver',
      {
        root: ['./'],
        extensions: ['.ios.ts', '.android.ts', '.ts', '.ios.tsx', '.android.tsx', '.tsx', '.jsx', '.js', '.json', '.svg'],
        alias: {
          '^@/(.+)': './src/\\1',
          '^@assets/(.+)': './assets/\\1',
        },
      },
    ],
  ],
};
"""

METRO_CONFIG = """const { getDefaultConfig, mergeConfig } = require('@react-native/metro-config');

const defaultConfig = getDefaultConfig(__dirname);
const { assetExts, sourceExts } = defaultConfig.resolver;

/**
 * Metro configuration: SVG files are imported as React components (react-native-svg-transformer).
 * https://reactnative.dev/docs/metro
 *
 * @type {import('@react-native/metro-config').MetroConfig}
 */
const config = {
  transformer: {
    babelTransformerPath: require.resolve('react-native-svg-transformer/react-native'),
  },
  resolver: {
    assetExts: assetExts.filter(ext => ext !== 'svg'),
    sourceExts: [...sourceExts, 'svg'],
  },
};

module.exports = mergeConfig(defaultConfig, config);
"""

RN_CONFIG = """module.exports = {
  project: { ios: {}, android: {} },
  // Fonts: put <PostScriptName>.ttf files here, then run `npx react-native-asset`.
  assets: ['./assets/fonts/'],
};
"""

ROOT_APP = "// Replaced by amber-ai-2-ui create_project.py (the template's default screen).\nexport { default } from './src/app/App';\n"

PLACEHOLDER_APP = """// Placeholder written by create_project.py --no-sample.
// Replace with src/app/App.tsx from references/react-native/shared-foundation.md.
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { parseLaunchOptions } from './launchOptions';

export default function App({ launchArgs }: { launchArgs?: Record<string, string> }) {
  const [launch] = useState(() => parseLaunchOptions(launchArgs));
  return (
    <View style={styles.root}>
      <Text testID="app.placeholder">{`__NAME__ scaffold${launch.useMockApi ? ' (mock API)' : ''}`}</Text>
    </View>
  );
}

const styles = StyleSheet.create({ root: { flex: 1, alignItems: 'center', justifyContent: 'center' } });
"""

SWIFT_HELPER = """

// AmberLaunchArgs (added by amber-ai-2-ui): debug/test launch arguments for the JS root component.
// `-use-mock-api -start-route home` -> ["use-mock-api": "true", "start-route": "home"] in props.launchArgs.
enum AmberLaunchArgs {
  static let keys: Set<String> = ["use-mock-api", "api-base-url", "mock-scenario", "ui-testing", "start-route"]

  static func fromProcess(_ arguments: [String] = ProcessInfo.processInfo.arguments) -> [String: String] {
    var result: [String: String] = [:]
    var index = 1
    while index < arguments.count {
      let token = arguments[index]
      index += 1
      guard token.hasPrefix("-") else { continue }
      let key = String(token.drop(while: { $0 == "-" }))
      guard keys.contains(key) else { continue }
      var value = "true"
      if index < arguments.count, !arguments[index].hasPrefix("-") {
        value = arguments[index]
        index += 1
      }
      if key == "mock-scenario", let existing = result[key] {
        result[key] = existing + "," + value
      } else {
        result[key] = value
      }
    }
    return result
  }
}
"""

KOTLIN_HELPER = """package __PACKAGE__

import android.content.Intent
import android.os.Bundle

/**
 * AmberLaunchArgs (added by amber-ai-2-ui): copies debug/test intent extras into the JS root
 * component's `launchArgs` prop, e.g.
 * adb shell am start -S -n <applicationId>/.MainActivity --es use-mock-api true --es start-route home
 */
object AmberLaunchArgs {
  private val KEYS = listOf("use-mock-api", "api-base-url", "mock-scenario", "ui-testing", "start-route")

  fun fromIntent(intent: Intent?): Bundle {
    val args = Bundle()
    val extras = intent?.extras
    if (extras != null) {
      for (key in KEYS) {
        if (extras.containsKey(key)) {
          @Suppress("DEPRECATION")
          val value = extras.get(key)
          args.putString(key, value?.toString() ?: "true")
        }
      }
    }
    return Bundle().apply { putBundle("launchArgs", args) }
  }
}
"""


class Overlay:
    def __init__(self, root, dry_run):
        self.root = root
        self.dry_run = dry_run
        self.written, self.skipped, self.notes = [], [], []

    def path(self, rel):
        return os.path.join(self.root, rel)

    def exists(self, rel):
        return os.path.exists(self.path(rel))

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as fh:
            return fh.read()

    def write(self, rel, content, overwrite=False, reason="new"):
        if self.exists(rel) and not overwrite:
            self.skipped.append(rel)
            return False
        if not self.dry_run:
            os.makedirs(os.path.dirname(self.path(rel)) or self.root, exist_ok=True)
            with open(self.path(rel), "w", encoding="utf-8") as fh:
                fh.write(content)
        self.written.append("%s (%s)" % (rel, reason))
        return True

    def mkdir(self, rel):
        if not self.dry_run:
            os.makedirs(self.path(rel), exist_ok=True)

    def note(self, text):
        self.notes.append(text)


def kebab(name):
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"-\1", name).lower()


def compact(text):
    """JS source without comments and whitespace, for template detection."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"(^|[^:])//[^\n]*", r"\1", text)
    return re.sub(r"\s+", "", text).replace('"', "'")


def extract_blocks(md_path):
    """Return {path: content} for every fenced block whose first line is `// File: <path>` or `# File: <path>`."""
    with open(md_path, encoding="utf-8") as fh:
        text = fh.read()
    blocks = {}
    for match in re.finditer(r"```[a-zA-Z]*\n(.*?)```", text, flags=re.S):
        body = match.group(1)
        first = body.split("\n", 1)[0]
        header = re.match(r"^\s*(?://|#)\s*File:\s*(\S+)", first)
        if header:
            blocks[header.group(1)] = body if body.endswith("\n") else body + "\n"
    return blocks


def collect_sources(arch):
    files = {}
    for name, only in SOURCES[arch]:
        md = os.path.join(REFS, name)
        if not os.path.exists(md):
            sys.exit("Reference not found: %s" % md)
        for rel, content in extract_blocks(md).items():
            if only is None or rel in only:
                files[rel] = content
    if arch == "clean":
        files.pop("src/core/network/services/authService.ts", None)
        files.pop("src/app/dependencies.ts", None)
        sheet = files.pop("src/features/home/screens/TransferSheet.tsx", None)
        if sheet:
            files["src/presentation/home/screens/TransferSheet.tsx"] = sheet
        for rel in list(files):
            content = files[rel].replace(
                "from '@/core/network/services/authService'; // clean: '@/domain/entities/User'",
                "from '@/domain/entities/User';")
            content = content.replace(
                "import { AuthEndpoints } from '@/core/network/services/authService';",
                "import { AuthEndpoints } from '@/data/remote/authEndpoints';")
            if rel == "src/navigation/RootNavigator.tsx":
                content = content.replace("'@/features/", "'@/presentation/")
            files[rel] = content
    return files


def is_sample(rel):
    return rel in SAMPLE_FILES or rel.startswith(SAMPLE_PREFIXES)


def caret_allows(spec, version):
    """True when `version` satisfies a caret range like ^5.5.2 (same major, not lower)."""
    match = re.fullmatch(r"\^(\d+)\.(\d+)\.(\d+)", spec.strip())
    target = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not match or not target:
        return False
    low = tuple(int(x) for x in match.groups())
    pin = tuple(int(x) for x in target.groups())
    if low[0] == 0:
        return pin[:2] == low[:2] and pin >= low
    return pin[0] == low[0] and pin >= low


def merge_package_json(ov, arch, pins, update_pins):
    pkg = json.loads(ov.read("package.json"))
    deps = pkg.setdefault("dependencies", {})
    dev = pkg.setdefault("devDependencies", {})
    wanted = dict(pins["deps"])
    wanted.update(pins["arch"][arch])
    wanted_dev = dict(pins["dev"])
    react = deps.get("react", pins["react"])
    changes = []

    def apply(section, name, version, label):
        current = section.get(name)
        if current is None:
            section[name] = version
            changes.append("+ %s %s@%s" % (label, name, version))
        elif current != version:
            if caret_allows(current, version):
                section[name] = version
                changes.append("~ %s %s %s -> %s (inside the template's range)" % (label, name, current, version))
            elif update_pins:
                section[name] = version
                changes.append("~ %s %s %s -> %s" % (label, name, current, version))
            else:
                ov.note("package.json keeps %s@%s (pin is %s; pass --update-pins to change)" % (name, current, version))

    for name, version in sorted(wanted.items()):
        apply(deps, name, version, "dependencies")
    for name, version in sorted(wanted_dev.items()):
        apply(dev, name, version, "devDependencies")
    for name, version in sorted(pins["dev_if_missing"].items()):
        if name not in dev and name not in deps:
            apply(dev, name, version, "devDependencies")
    if "react-test-renderer" not in dev:
        apply(dev, "react-test-renderer", react, "devDependencies")
    elif dev["react-test-renderer"] != react:
        ov.note("react-test-renderer@%s differs from react@%s; they must match" % (dev["react-test-renderer"], react))

    scripts = pkg.setdefault("scripts", {})
    for name, command in SCRIPTS.items():
        if name not in scripts:
            scripts[name] = command
            changes.append("+ script %s" % name)

    pkg["dependencies"] = dict(sorted(deps.items()))
    pkg["devDependencies"] = dict(sorted(dev.items()))
    if changes:
        ov.write("package.json", json.dumps(pkg, indent=2) + "\n", overwrite=True, reason="merged: %d changes" % len(changes))
        for change in changes:
            print("  package.json " + change)
    return pkg


def merge_tsconfig(ov):
    paths = {"@/*": ["./src/*"], "@assets/*": ["./assets/*"]}
    if not ov.exists("tsconfig.json"):
        ov.write("tsconfig.json", json.dumps({"extends": "@react-native/typescript-config",
                                              "compilerOptions": {"paths": paths}}, indent=2) + "\n")
        return
    try:
        config = json.loads(ov.read("tsconfig.json"))
    except ValueError:
        ov.note('tsconfig.json is not plain JSON (comments?). Add by hand: "compilerOptions": {"paths": %s}'
                % json.dumps(paths))
        return
    options = config.setdefault("compilerOptions", {})
    current = options.setdefault("paths", {})
    missing = {k: v for k, v in paths.items() if k not in current}
    if missing:
        current.update(missing)
        ov.write("tsconfig.json", json.dumps(config, indent=2) + "\n", overwrite=True, reason="merged paths")


def replace_if_template(ov, rel, content, is_template, already_done, manual):
    if not ov.exists(rel):
        ov.write(rel, content)
        return
    current = ov.read(rel)
    if already_done(current):
        ov.skipped.append(rel)
        return
    if is_template(current):
        ov.write(rel, content, overwrite=True, reason="replaced untouched template")
    else:
        ov.note("%s was customised; merge by hand: %s" % (rel, manual))


def overlay_configs(ov, files):
    replace_if_template(
        ov, "babel.config.js", BABEL_CONFIG,
        lambda c: re.fullmatch(r"module\.exports=\{presets:\['module:@react-native/babel-preset'\],?\};?", compact(c)) is not None,
        lambda c: "module-resolver" in c,
        "add the module-resolver plugin from references/react-native/PLATFORM.md (aliases ^@/ and ^@assets/)")
    replace_if_template(
        ov, "metro.config.js", METRO_CONFIG,
        lambda c: "svg" not in c and "constconfig={};" in compact(c)
        and "module.exports=mergeConfig(getDefaultConfig(__dirname),config);" in compact(c),
        lambda c: "react-native-svg-transformer" in c,
        "set transformer.babelTransformerPath to react-native-svg-transformer/react-native and move 'svg' "
        "from assetExts to sourceExts")
    replace_if_template(
        ov, "jest.config.js", files["jest.config.js"],
        lambda c: re.fullmatch(r"module\.exports=\{preset:'react-native',?\};?", compact(c)) is not None,
        lambda c: "jest.setup.js" in c,
        "add setupFiles jest.setup.js, moduleNameMapper (svg, @/, @assets/), testMatch and transformIgnorePatterns "
        "from shared-foundation.md")
    if not ov.exists("react-native.config.js"):
        ov.write("react-native.config.js", RN_CONFIG)
    elif "assets" not in ov.read("react-native.config.js"):
        ov.note("react-native.config.js: add assets: ['./assets/fonts/'] for font linking")
    else:
        ov.skipped.append("react-native.config.js")
    replace_if_template(
        ov, "App.tsx", ROOT_APP,
        lambda c: "NewAppScreen" in c or "new-app-screen" in c or "Edit <Text" in c or "Edit App.tsx" in c,
        lambda c: "src/app/App" in c,
        "make App.tsx re-export ./src/app/App (export { default } from './src/app/App';)")


def patch_ios(ov, name):
    ios = ov.path("ios")
    candidates = []
    if os.path.isdir(ios):
        for entry in sorted(os.listdir(ios)):
            path = os.path.join(ios, entry, "AppDelegate.swift")
            if os.path.isfile(path):
                candidates.append(os.path.relpath(path, ov.root))
    preferred = "ios/%s/AppDelegate.swift" % name
    rel = preferred if preferred in candidates else (candidates[0] if candidates else None)
    if not rel:
        ov.note("iOS: no ios/*/AppDelegate.swift found; launch arguments are not bridged (see PLATFORM.md)")
        return
    text = ov.read(rel)
    if "AmberLaunchArgs" in text:
        ov.skipped.append(rel)
        return
    pattern = re.compile(r'(factory\.startReactNative\(\s*withModuleName:\s*"[^"]*",\s*in:\s*window,)(\s*)(launchOptions:\s*launchOptions\s*\))')
    if not pattern.search(text):
        ov.note("iOS: %s has no template startReactNative(...) call; pass "
                "initialProperties: [\"launchArgs\": AmberLaunchArgs.fromProcess()] by hand" % rel)
        return
    text = pattern.sub(lambda m: '%s%sinitialProperties: ["launchArgs": AmberLaunchArgs.fromProcess()],%s%s'
                       % (m.group(1), m.group(2), m.group(2), m.group(3)), text, count=1)
    ov.write(rel, text.rstrip("\n") + "\n" + SWIFT_HELPER, overwrite=True, reason="patched: launchArgs initial property")


def patch_android(ov):
    java = ov.path("android/app/src/main/java")
    target = None
    if os.path.isdir(java):
        for dirpath, _, filenames in os.walk(java):
            if "MainActivity.kt" in filenames:
                target = os.path.join(dirpath, "MainActivity.kt")
                break
    if not target:
        ov.note("Android: MainActivity.kt not found; intent extras are not bridged (see PLATFORM.md)")
        return
    rel = os.path.relpath(target, ov.root)
    text = ov.read(rel)
    package = re.search(r"^package\s+([\w.]+)", text, flags=re.M)
    klass = re.search(r"class\s+(\w+)\s*:\s*ReactActivity\(\)", text)
    if not package or not klass:
        ov.note("Android: could not read package/class of %s; add AmberLaunchArgs by hand" % rel)
        return
    helper_rel = os.path.join(os.path.dirname(rel), "AmberLaunchArgs.kt")
    ov.write(helper_rel, KOTLIN_HELPER.replace("__PACKAGE__", package.group(1)))
    if "AmberLaunchArgs" in text:
        ov.skipped.append(rel)
        return
    pattern = re.compile(r"=\s*DefaultReactActivityDelegate\(\s*this,\s*mainComponentName,\s*fabricEnabled\s*\)")
    if not pattern.search(text):
        ov.note("Android: %s has no template createReactActivityDelegate(); override getLaunchOptions() by hand "
                "to return AmberLaunchArgs.fromIntent(intent)" % rel)
        return
    replacement = ("=\n      object : DefaultReactActivityDelegate(this, mainComponentName, fabricEnabled) {\n"
                   "        // AmberLaunchArgs: debug/test intent extras -> root component's `launchArgs` prop\n"
                   "        override fun getLaunchOptions(): Bundle = AmberLaunchArgs.fromIntent(this@%s.intent)\n"
                   "      }" % klass.group(1))
    text = pattern.sub(lambda m: replacement, text, count=1)
    if not re.search(r"^import\s+android\.os\.Bundle\s*$", text, flags=re.M):
        text = re.sub(r"^(import\s)", "import android.os.Bundle\n\\1", text, count=1, flags=re.M)
    ov.write(rel, text, overwrite=True, reason="patched: getLaunchOptions")


def report_ids(ov, bundle_id):
    found = []
    gradle = ov.path("android/app/build.gradle")
    if os.path.exists(gradle):
        with open(gradle, encoding="utf-8") as fh:
            match = re.search(r'applicationId\s+"([^"]+)"', fh.read())
        if match:
            found.append(("Android applicationId", match.group(1)))
    ios = ov.path("ios")
    if os.path.isdir(ios):
        for entry in os.listdir(ios):
            pbx = os.path.join(ios, entry, "project.pbxproj")
            if entry.endswith(".xcodeproj") and os.path.exists(pbx):
                with open(pbx, encoding="utf-8") as fh:
                    ids = sorted(set(re.findall(r"PRODUCT_BUNDLE_IDENTIFIER = \"?([^\";]+)\"?;", fh.read())))
                for value in ids:
                    if not value.endswith("Tests"):
                        found.append(("iOS PRODUCT_BUNDLE_IDENTIFIER", value))
    for label, value in found:
        flag = "" if value == bundle_id else "   <-- differs from --bundle-id %s: change it in Xcode / build.gradle" % bundle_id
        print("  %s: %s%s" % (label, value, flag))


def write_structure(ov, arch, features):
    layout = LAYOUTS[arch]
    lines = ["# Source structure: %s (React Native)" % arch, "",
             "<!-- generated by amber-ai-2-ui create_project.py -->", "",
             "Generated by amber-ai-2-ui. Keep to these rules when adding code.", "",
             "## Rules", ""]
    lines += ["- " + rule for rule in layout["rules"]]
    lines += ["- testID=\"<screen>.<element>\" + accessibilityLabel on every interactive element and asserted text.",
              "- Mock vs live only in src/core/network/AppEnvironment.ts; run gen_mock_index.py after changing src/mockdata.",
              "", "## Shared folders", ""]
    lines += ["- `%s/`" % d for d in COMMON_DIRS + layout["shared"]]
    lines += ["", "## Features", ""]
    lines += ["- `%s/%s/` -> %s" % (layout["feature_root"], kebab(f), ", ".join(layout["feature"])) for f in features]
    content = "\n".join(lines) + "\n"
    marker = "generated by amber-ai-2-ui create_project.py"
    if ov.exists("STRUCTURE.md") and ov.read("STRUCTURE.md") == content:
        ov.skipped.append("STRUCTURE.md")
        return
    overwrite = ov.exists("STRUCTURE.md") and marker in ov.read("STRUCTURE.md")
    ov.write("STRUCTURE.md", content, overwrite=overwrite, reason="architecture rules")


def run_mock_index(ov):
    spec = importlib.util.spec_from_file_location("gen_mock_index", os.path.join(HERE, "gen_mock_index.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    mock_dir = ov.path("src/mockdata")
    if ov.dry_run and not os.path.isdir(mock_dir):
        ov.written.append("src/mockdata/index.ts (generated)")
        return
    body, files, problems = module.build(mock_dir)
    for problem in problems:
        ov.note("mockdata: " + problem)
    index = os.path.join(mock_dir, "index.ts")
    current = open(index, encoding="utf-8").read() if os.path.exists(index) else None
    if current is not None and not current.startswith("// AUTO-GENERATED by gen_mock_index.py"):
        ov.note("src/mockdata/index.ts is not generated by gen_mock_index.py; left untouched")
        return
    if current != body:
        ov.write("src/mockdata/index.ts", body, overwrite=True, reason="generated, %d mock files" % len(files))
    else:
        ov.skipped.append("src/mockdata/index.ts")


def init_command(args, rn_version):
    parent = os.path.dirname(args.dir)
    cmd = ["npx", "--yes", "@react-native-community/cli@%s" % CLI_VERSION, "init", args.name,
           "--version", rn_version, "--package-name", args.bundle_id, "--directory", os.path.basename(args.dir),
           "--skip-install", "--install-pods", "false", "--skip-git-init"]
    return parent, cmd


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="App name: letters and digits, starts with a letter (ShopApp)")
    ap.add_argument("--bundle-id", required=True, help="iOS bundle id / Android applicationId (com.example.shop)")
    ap.add_argument("--dir", required=True, help="Project directory (contains package.json after init)")
    ap.add_argument("--arch", required=True, choices=ARCHS)
    ap.add_argument("--features", default="Login,Home", help="Comma-separated UpperCamelCase feature names")
    ap.add_argument("--rn-version", default=DEFAULT_RN)
    ap.add_argument("--allow-network", action="store_true", help="Run the init command (downloads the template)")
    ap.add_argument("--no-sample", action="store_true", help="Infrastructure only; skip the Login -> Home sample")
    ap.add_argument("--update-pins", action="store_true", help="Replace existing dependency versions with the pins")
    ap.add_argument("--skip-native-patch", action="store_true", help="Do not patch AppDelegate.swift / MainActivity.kt")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not re.match(r"^[A-Za-z][A-Za-z0-9]*$", args.name):
        sys.exit("--name must be letters and digits and start with a letter: %s" % args.name)
    if not re.match(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$", args.bundle_id):
        sys.exit("--bundle-id must look like com.example.app: %s" % args.bundle_id)
    features = [f.strip() for f in args.features.split(",") if f.strip()]
    bad = [f for f in features if not re.match(r"^[A-Z][A-Za-z0-9]*$", f)]
    if bad:
        sys.exit("Feature names must be UpperCamelCase: %s" % ", ".join(bad))
    args.dir = os.path.abspath(args.dir)

    pins = PINS.get(args.rn_version)
    if pins is None:
        print("WARNING: library pins were cross-checked only for react-native %s; using them for %s. "
              "Check React Navigation / Screens / SVG compatibility before installing."
              % (", ".join(PINS), args.rn_version), file=sys.stderr)
        pins = PINS[DEFAULT_RN]

    if not os.path.exists(os.path.join(args.dir, "package.json")):
        parent, cmd = init_command(args, args.rn_version)
        if os.path.isdir(args.dir) and os.listdir(args.dir):
            sys.exit("%s exists, is not empty and has no package.json. Choose an empty or new --dir." % args.dir)
        printable = "cd %s && %s" % (shlex.quote(parent), " ".join(shlex.quote(c) for c in cmd))
        if not args.allow_network:
            print("No package.json in %s. Creating the project downloads the React Native template "
                  "(network; ask the user first). Command:\n\n  %s\n\n"
                  "Then re-run this script without --allow-network to overlay the structure "
                  "(or re-run with --allow-network to do both)." % (args.dir, printable))
            sys.exit(3)
        if args.dry_run:
            print("Would run: %s" % printable)
            sys.exit(0)
        os.makedirs(parent, exist_ok=True)
        print("Running: %s" % printable)
        if subprocess.call(cmd, cwd=parent) != 0:
            sys.exit("init failed; nothing was overlaid")
        if not os.path.exists(os.path.join(args.dir, "package.json")):
            sys.exit("init finished but %s/package.json is missing" % args.dir)

    ov = Overlay(args.dir, args.dry_run)
    print("%s overlay for %s (%s) in %s" % ("Planning" if args.dry_run else "Applying", args.name, args.arch, args.dir))

    merge_package_json(ov, args.arch, pins, args.update_pins)
    merge_tsconfig(ov)

    files = collect_sources(args.arch)
    files = {rel: content.replace("com.example.shop", args.bundle_id) for rel, content in files.items()}
    overlay_configs(ov, files)

    layout = LAYOUTS[args.arch]
    for rel in COMMON_DIRS + layout["shared"]:
        ov.mkdir(rel)
    for feature in features:
        for sub in layout["feature"]:
            ov.mkdir("%s/%s/%s" % (layout["feature_root"], kebab(feature), sub))

    for rel in sorted(files):
        if rel in CONFIG_FILES:
            continue
        if args.no_sample and is_sample(rel):
            continue
        ov.write(rel, files[rel])
    if args.no_sample:
        ov.write("src/app/App.tsx", PLACEHOLDER_APP.replace("__NAME__", args.name), reason="placeholder")

    ov.write("assets/icons/eye.svg", EYE_SVG)
    ov.write("assets/fonts/.gitkeep", "")
    mock_dir = ov.path("src/mockdata")
    has_json = os.path.isdir(mock_dir) and any(f.endswith(".json") for f in os.listdir(mock_dir))
    if not args.no_sample and not has_json:
        for name, payload in SAMPLE_MOCKS.items():
            ov.write("src/mockdata/" + name, json.dumps(payload, indent=2) + "\n", reason="sample mock")
    run_mock_index(ov)
    write_structure(ov, args.arch, features)

    if not args.skip_native_patch:
        patch_ios(ov, args.name)
        patch_android(ov)
    report_ids(ov, args.bundle_id)

    print("\n%s %d file(s):" % ("Would write" if args.dry_run else "Wrote", len(ov.written)))
    for item in ov.written:
        print("  + " + item)
    if ov.skipped:
        print("Kept %d existing file(s) unchanged: %s" % (len(ov.skipped), ", ".join(sorted(set(ov.skipped)))))
    if ov.notes:
        print("\nManual follow-ups:")
        for note in ov.notes:
            print("  - " + note)
    print("\nNext (each downloads; ask the user first):\n"
          "  cd %s && npm install\n"
          "  cd ios && LANG=en_US.UTF-8 pod install && cd ..\n"
          "Then: npx react-native-asset (after adding fonts), npx tsc --noEmit, npm test,\n"
          "      npx react-native run-ios --simulator \"<device>\" / npx react-native run-android"
          % shlex.quote(args.dir))


if __name__ == "__main__":
    main()
