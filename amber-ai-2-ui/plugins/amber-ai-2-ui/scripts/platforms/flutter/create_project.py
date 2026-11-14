#!/usr/bin/env python3
"""Create (or prepare) a Flutter project for amber-ai-2-ui and overlay the architecture scaffold.

1. If --dir has no pubspec.yaml, runs (offline, from the SDK's bundled templates):
       flutter create --no-pub --org <org> --project-name <name> --platforms ios,android <dir>
   `--no-pub` skips `flutter pub get`, which downloads packages: Phase 3 asks the user first.
2. Overlays, never overwriting user files:
   - pubspec.yaml: pinned dependencies for the architecture, flutter/assets folders, a commented
     fonts block (fresh project: merged into the generated file; existing: only missing entries);
   - analysis_options.yaml (fresh projects only; existing ones are left alone);
   - lib/ folders for the architecture and features, comment-only placeholder files for every
     shared-foundation file (the project still compiles);
   - test/, integration_test/, test_driver/integration_test.dart (screenshot driver);
   - assets/mockdata/ (Login sample mocks when "login" is a feature), assets/icons/,
     assets/images/, fonts/.
   Only flutter create's default lib/main.dart and test/widget_test.dart are ever replaced.

Usage:
  python3 create_project.py --name shop_app --org com.example --dir <path> \
      --arch bloc|riverpod|provider-mvvm|clean-bloc [--features "login,home"] [--flutter flutter]

References: skills/architecture-patterns/references/flutter/{PLATFORM,shared-foundation,<arch>}.md
Python 3.9+, standard library only.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

ARCHES = ("bloc", "riverpod", "provider-mvvm", "clean-bloc")

# Pins: keep in sync with references/flutter/PLATFORM.md section 3.
COMMON_DEPS = [
    ("go_router", "^16.0.0"),
    ("http", "^1.4.0"),
    ("flutter_secure_storage", "^9.2.4"),
    ("shared_preferences", "^2.5.3"),
    ("flutter_svg", "^2.2.0"),
]
ARCH_DEPS = {
    "bloc": [("flutter_bloc", "^9.1.1"), ("equatable", "^2.0.7")],
    "clean-bloc": [("flutter_bloc", "^9.1.1"), ("equatable", "^2.0.7")],
    "riverpod": [("flutter_riverpod", "^2.6.1")],
    "provider-mvvm": [("provider", "^6.1.5")],
}
COMMON_DEV_DEPS = [("flutter_lints", "^6.0.0"), ("mocktail", "^1.0.4")]
ARCH_DEV_DEPS = {
    "bloc": [("bloc_test", "^10.0.0")],
    "clean-bloc": [("bloc_test", "^10.0.0")],
    "riverpod": [],
    "provider-mvvm": [],
}
SDK_DEV_DEPS = ["flutter_test", "integration_test", "flutter_driver"]
ASSET_DIRS = ["assets/mockdata/", "assets/icons/", "assets/images/"]

SHARED_FILES = [
    ("lib/core/config/launch_options.dart", "Configuration"),
    ("lib/core/network/endpoint.dart", "Networking"),
    ("lib/core/network/api_exception.dart", "Networking"),
    ("lib/core/network/api_client.dart", "Networking"),
    ("lib/core/network/http_api_client.dart", "Networking"),
    ("lib/core/network/mock_api_client.dart", "Networking"),
    ("lib/core/network/app_environment.dart", "Networking"),
    ("lib/core/storage/token_store.dart", "Storage and utilities"),
    ("lib/core/utils/validators.dart", "Storage and utilities"),
    ("lib/design_system/tokens/app_colors.dart", "Design system / Tokens"),
    ("lib/design_system/tokens/app_gradients.dart", "Design system / Tokens"),
    ("lib/design_system/tokens/app_text_styles.dart", "Design system / Tokens"),
    ("lib/design_system/tokens/app_dimensions.dart", "Design system / Tokens"),
    ("lib/design_system/tokens/app_theme.dart", "Design system / Tokens"),
    ("lib/design_system/theme_controller.dart", "Design system / Tokens"),
    ("lib/design_system/components/test_id.dart", "Design system / Components"),
    ("lib/design_system/components/primary_button.dart", "Design system / Components"),
    ("lib/design_system/components/app_text_field.dart", "Design system / Components"),
    ("lib/design_system/components/app_svg_icon.dart", "Design system / Components"),
    ("lib/design_system/components/app_toast.dart", "Design system / Components"),
    ("lib/design_system/components/app_bottom_sheet.dart", "Design system / Components"),
    ("lib/app/routes.dart", "App shell and routes"),
    ("lib/app/app_shell.dart", "App shell and routes"),
]

# (placeholder files, folders without files) per architecture. {f} = feature folder name.
ARCH_LAYOUT = {
    "bloc": {
        "files": ["lib/app/app.dart", "lib/app/app_dependencies.dart", "lib/app/router.dart"],
        "dirs": ["lib/data/models", "lib/data/endpoints", "lib/data/repositories", "test/data", "test/doubles"],
        "feature_dirs": ["lib/features/{f}/bloc", "lib/features/{f}/view", "lib/features/{f}/widgets",
                         "test/features/{f}"],
    },
    "riverpod": {
        "files": ["lib/app/app.dart", "lib/app/providers.dart", "lib/app/router.dart"],
        "dirs": ["lib/data/models", "lib/data/endpoints", "lib/data/repositories", "test/data", "test/doubles"],
        "feature_dirs": ["lib/features/{f}/providers", "lib/features/{f}/view", "lib/features/{f}/widgets",
                         "test/features/{f}"],
    },
    "provider-mvvm": {
        "files": ["lib/app/app.dart", "lib/app/app_dependencies.dart", "lib/app/router.dart"],
        "dirs": ["lib/data/models", "lib/data/endpoints", "lib/data/services", "test/data", "test/doubles"],
        "feature_dirs": ["lib/features/{f}/view_models", "lib/features/{f}/views", "lib/features/{f}/widgets",
                         "test/features/{f}"],
    },
    "clean-bloc": {
        "files": ["lib/app/app.dart", "lib/app/router.dart", "lib/di/app_container.dart"],
        "dirs": ["lib/domain/entities", "lib/domain/errors", "lib/domain/repositories", "lib/domain/usecases",
                 "lib/data/dtos", "lib/data/mappers", "lib/data/datasources/remote", "lib/data/repositories",
                 "test/domain", "test/data", "test/doubles"],
        "feature_dirs": ["lib/presentation/{f}/bloc", "lib/presentation/{f}/view", "lib/presentation/{f}/widgets",
                         "test/presentation/{f}"],
    },
}

DART_RESERVED = {
    "abstract", "as", "assert", "async", "await", "break", "case", "catch", "class", "const", "continue",
    "default", "deferred", "do", "dynamic", "else", "enum", "export", "extends", "extension", "external",
    "factory", "false", "final", "finally", "for", "function", "get", "if", "implements", "import", "in",
    "interface", "is", "late", "library", "mixin", "new", "null", "on", "operator", "part", "required",
    "rethrow", "return", "set", "show", "static", "super", "switch", "sync", "this", "throw", "true", "try",
    "typedef", "var", "void", "while", "with", "yield", "flutter", "test",
}

ANALYSIS_OPTIONS = """\
# Generated by amber-ai-2-ui create_project.py (see references/flutter/PLATFORM.md).
include: package:flutter_lints/flutter.yaml

analyzer:
  exclude:
    - build/**
    - ios/**
    - android/**
  language:
    strict-casts: true

linter:
  rules:
    always_declare_return_types: true
    avoid_dynamic_calls: true
    prefer_final_locals: true
    prefer_single_quotes: true
    unawaited_futures: true
    use_super_parameters: true
    # House style: private fields assigned from named constructor parameters.
    prefer_initializing_formals: false
"""

FONTS_COMMENT = """\
  # Fonts from Design_System.md (TTF/OTF in fonts/). `family` is what TextStyle.fontFamily uses.
  # fonts:
  #   - family: Inter
  #     fonts:
  #       - asset: fonts/Inter-Regular.ttf
  #       - asset: fonts/Inter-SemiBold.ttf
  #         weight: 600
"""

MOCK_LOGIN = {"accessToken": "mock-token", "user": {"id": "u_1", "firstName": "Priya"}}
MOCK_LOGIN_INVALID = {"__httpStatus": 401, "code": "INVALID_CREDENTIALS",
                      "message": "Email or password is incorrect"}

DRIVER = """\
import 'dart:io';

import 'package:integration_test/integration_test_driver_extended.dart';

/// Host side of `flutter drive`: saves every `binding.takeScreenshot(name)` to
/// `$SCREENSHOT_DIR/<name>.png` (default build/screenshots). See references/flutter/PLATFORM.md §12.
Future<void> main() => integrationDriver(
      onScreenshot: (String name, List<int> bytes, [Map<String, Object?>? args]) async {
        final dir = Platform.environment['SCREENSHOT_DIR'] ?? 'build/screenshots';
        final file = File('$dir/$name.png');
        await file.parent.create(recursive: true);
        await file.writeAsBytes(bytes);
        return true;
      },
    );
"""


def placeholder_app(name, arch):
    return """\
import 'package:flutter/material.dart';

/// Temporary app shown until Phase 4.1 writes the real composition root
/// (references/flutter/{arch}.md). Delete this file and the smoke tests that use it then.
class PlaceholderApp extends StatelessWidget {{
  const PlaceholderApp({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return const MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(body: Center(child: Text('{name}', key: Key('placeholder.title')))),
    );
  }}
}}
""".format(name=name, arch=arch)


def placeholder_main(name, arch):
    return """\
import 'package:flutter/widgets.dart';

import 'app/placeholder_app.dart';

// Scaffolded by amber-ai-2-ui create_project.py (arch: {arch}).
// Phase 4.1 replaces this file with main.dart from references/flutter/{arch}.md.
void main() {{
  runApp(const PlaceholderApp());
}}
""".format(arch=arch)


def placeholder_widget_test(name):
    return """\
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:{name}/app/placeholder_app.dart';

// Smoke test for the scaffold. Phase 5 replaces it with tests from the architecture reference.
void main() {{
  testWidgets('placeholder app renders', (tester) async {{
    await tester.pumpWidget(const PlaceholderApp());
    expect(find.byKey(const Key('placeholder.title')), findsOneWidget);
  }});
}}
""".format(name=name)


def placeholder_integration_test(name):
    return """\
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:{name}/app/placeholder_app.dart';

// Device smoke test: flutter test integration_test -d <device-id>
// Phase 5 replaces it with the flow tests from the architecture reference.
void main() {{
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('placeholder app launches on a device', (tester) async {{
    await tester.pumpWidget(const PlaceholderApp());
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('placeholder.title')), findsOneWidget);
  }});
}}
""".format(name=name)


def dart_placeholder(path, reference, section, arch):
    return ("// File: {path}\n"
            "// Placeholder created by amber-ai-2-ui create_project.py (arch: {arch}).\n"
            "// Phase 4.1 replaces it with the code from\n"
            "// skills/architecture-patterns/references/flutter/{reference} ({section}).\n"
            ).format(path=path, arch=arch, reference=reference, section=section)


class Overlay:
    def __init__(self, root):
        self.root = root
        self.created = []
        self.replaced = []
        self.skipped = []

    def path(self, rel):
        return os.path.join(self.root, rel)

    def mkdir(self, rel, keep=True):
        full = self.path(rel)
        os.makedirs(full, exist_ok=True)
        if keep and not os.listdir(full):
            with open(os.path.join(full, ".gitkeep"), "w") as fh:
                fh.write("")

    def write_new(self, rel, content):
        """Writes only if the file does not exist."""
        full = self.path(rel)
        if os.path.exists(full):
            self.skipped.append(rel)
            return False
        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        with open(full, "w") as fh:
            fh.write(content)
        # A folder that now has a real file no longer needs its .gitkeep.
        keep = os.path.join(os.path.dirname(full), ".gitkeep")
        if os.path.exists(keep):
            os.remove(keep)
        self.created.append(rel)
        return True

    def replace(self, rel, content):
        with open(self.path(rel), "w") as fh:
            fh.write(content)
        self.replaced.append(rel)


def snake_case(raw):
    value = raw.strip()
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return value


def is_default_main(text):
    counter = "MyHomePage" in text and ("_incrementCounter" in text or "You have pushed the button" in text)
    empty = "class MainApp" in text and "Hello World!" in text
    return counter or empty


def is_default_widget_test(text):
    return "Counter increments smoke test" in text or ("MainApp" in text and "flutter_test" in text
                                                      and "Hello World" in text)


TOP_KEY = re.compile(r"^([A-Za-z_][\w-]*):")


def find_block(lines, key):
    """Returns (start, end) line indexes of a top-level block (start = the 'key:' line), or None."""
    start = None
    for i, line in enumerate(lines):
        m = TOP_KEY.match(line)
        if m and m.group(1) == key:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if TOP_KEY.match(lines[j]):
            end = j
            break
    return start, end


def insertion_point(lines, start, end):
    """After the last indented, non-comment line of the block (or right after the key)."""
    point = start + 1
    for k in range(start + 1, end):
        stripped = lines[k].strip()
        if stripped and not stripped.startswith("#") and lines[k].startswith(" "):
            point = k + 1
    return point


def existing_packages(lines, start, end):
    names = set()
    for k in range(start + 1, end):
        m = re.match(r"^  ([A-Za-z_]\w*):", lines[k])
        if m:
            names.add(m.group(1))
    return names


def merge_dependencies(lines, key, pinned, sdk_names, notes):
    block = find_block(lines, key)
    if block is None:
        lines.extend(["", key + ":"])
        block = (len(lines) - 1, len(lines))
    start, end = block
    present = existing_packages(lines, start, end)
    versions = {}
    for k in range(start + 1, end):
        m = re.match(r"^  ([A-Za-z_]\w*):\s*(\S+)", lines[k])
        if m:
            versions[m.group(1)] = m.group(2).strip("'\"")
    new_lines = []
    for sdk in sdk_names:
        if sdk not in present:
            new_lines += ["  %s:" % sdk, "    sdk: flutter"]
    for package, version in pinned:
        if package in present:
            if versions.get(package) == version:
                continue
            notes.append("%s: kept the existing %s entry (wanted %s)" % (key, package, version))
        else:
            new_lines.append("  %s: %s" % (package, version))
    if new_lines:
        point = insertion_point(lines, start, end)
        lines[point:point] = new_lines
    return lines


def merge_flutter_section(lines, notes):
    block = find_block(lines, "flutter")
    if block is None:
        lines.extend(["", "flutter:", "  uses-material-design: true"])
        block = find_block(lines, "flutter")
    start, end = block
    assets_line = None
    for k in range(start + 1, end):
        if re.match(r"^  assets:\s*$", lines[k]):
            assets_line = k
            break
    if assets_line is None:
        anchor = start + 1
        for k in range(start + 1, end):
            if re.match(r"^  uses-material-design:", lines[k]):
                anchor = k + 1
                break
        new = ["", "  assets:"] + ["    - %s" % d for d in ASSET_DIRS]
        lines[anchor:anchor] = new
    else:
        listed = set()
        last = assets_line
        for k in range(assets_line + 1, end):
            m = re.match(r"^    - (.+?)\s*$", lines[k])
            if m:
                listed.add(m.group(1))
                last = k
            elif lines[k].strip() and not lines[k].strip().startswith("#"):
                break
        missing = ["    - %s" % d for d in ASSET_DIRS if d not in listed]
        if missing:
            lines[last + 1:last + 1] = missing
        else:
            notes.append("flutter/assets: all asset folders already listed")
    block = find_block(lines, "flutter")
    start, end = block
    has_fonts = any(re.match(r"^  fonts:", lines[k]) for k in range(start + 1, end))
    has_our_comment = any("Design_System.md" in lines[k] for k in range(start + 1, end))
    if not has_fonts and not has_our_comment:
        point = insertion_point(lines, start, end)
        lines[point:point] = [""] + FONTS_COMMENT.rstrip("\n").split("\n")
    return lines


def overlay_pubspec(overlay, arch, notes):
    rel = "pubspec.yaml"
    with open(overlay.path(rel)) as fh:
        original = fh.read()
    lines = original.split("\n")
    lines = merge_dependencies(lines, "dependencies", COMMON_DEPS + ARCH_DEPS[arch], ["flutter"], notes)
    lines = merge_dependencies(lines, "dev_dependencies", COMMON_DEV_DEPS + ARCH_DEV_DEPS[arch],
                               SDK_DEV_DEPS, notes)
    lines = merge_flutter_section(lines, notes)
    text = "\n".join(lines)
    if not text.endswith("\n"):
        text += "\n"
    if text != original:
        overlay.replace(rel, text)
    else:
        notes.append("pubspec.yaml: already up to date")


def run_flutter_create(flutter, name, org, directory):
    cmd = [flutter, "create", "--no-pub", "--org", org, "--project-name", name,
           "--platforms", "ios,android", directory]
    print("$ " + " ".join(cmd))
    env = dict(os.environ)
    env.setdefault("FLUTTER_SUPPRESS_ANALYTICS", "true")
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True, timeout=600, env=env)
    except subprocess.TimeoutExpired:
        sys.exit("flutter create timed out after 10 minutes (was it downloading SDK artifacts?).")
    print(proc.stdout.strip())
    if proc.returncode != 0:
        sys.exit("flutter create failed (exit %d)." % proc.returncode)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="Dart package name, snake_case (e.g. shop_app)")
    ap.add_argument("--org", required=True, help="Reverse domain (e.g. com.example)")
    ap.add_argument("--dir", required=True, help="Project directory (created by flutter create if needed)")
    ap.add_argument("--arch", required=True, choices=ARCHES)
    ap.add_argument("--features", default="", help='Comma-separated feature names, e.g. "login,home"')
    ap.add_argument("--flutter", default="flutter", help="flutter executable (default: flutter on PATH)")
    ap.add_argument("--scaffold-existing", action="store_true",
                    help="Existing project: also add lib/ placeholders and smoke tests (default: only "
                         "pubspec entries, asset/font folders, mock data and the screenshot driver)")
    args = ap.parse_args()

    name = args.name
    if not re.match(r"^[a-z][a-z0-9_]*$", name) or name in DART_RESERVED:
        sys.exit("--name must be a valid Dart package name (lowercase snake_case, not a reserved word).")
    if not re.match(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z][A-Za-z0-9_-]*)+$", args.org):
        sys.exit("--org must be a reverse domain such as com.example.")
    features = []
    for raw in args.features.split(","):
        if raw.strip():
            feature = snake_case(raw)
            if not re.match(r"^[a-z][a-z0-9_]*$", feature):
                sys.exit("Invalid feature name: %r" % raw)
            if feature not in features:
                features.append(feature)

    root = os.path.abspath(args.dir)
    pubspec = os.path.join(root, "pubspec.yaml")
    fresh = False
    if not os.path.exists(pubspec):
        if shutil.which(args.flutter) is None and not os.path.exists(args.flutter):
            sys.exit("flutter not found. Install Flutter or pass --flutter <path>.")
        run_flutter_create(args.flutter, name, args.org, root)
        fresh = True
        if not os.path.exists(pubspec):
            sys.exit("flutter create finished but %s is missing." % pubspec)
    else:
        print("Existing Flutter project found at %s: overlay only, no files will be overwritten." % root)
        with open(pubspec) as fh:
            m = re.search(r"^name:\s*([A-Za-z0-9_]+)", fh.read(), re.M)
        if m and m.group(1) != name:
            print("NOTE: pubspec name is %r, not %r; imports must use package:%s/." % (m.group(1), name, m.group(1)))
            name = m.group(1)

    overlay = Overlay(root)
    notes = []

    overlay_pubspec(overlay, args.arch, notes)

    if fresh:
        overlay.replace("analysis_options.yaml", ANALYSIS_OPTIONS)
    elif not os.path.exists(overlay.path("analysis_options.yaml")):
        overlay.write_new("analysis_options.yaml", ANALYSIS_OPTIONS)
    else:
        notes.append("analysis_options.yaml: existing file kept (suggested rules in PLATFORM.md)")

    # Asset and font folders.
    for rel in ["assets/mockdata", "assets/icons", "assets/images", "fonts"]:
        overlay.mkdir(rel)
    if "login" in features:
        overlay.write_new("assets/mockdata/auth_login.json", json.dumps(MOCK_LOGIN, indent=2) + "\n")
        overlay.write_new("assets/mockdata/auth_login__invalid_credentials.json",
                          json.dumps(MOCK_LOGIN_INVALID, indent=2) + "\n")

    scaffold = fresh or args.scaffold_existing
    if not scaffold:
        notes.append("existing project: lib/ and test/ scaffold skipped (follow the project's conventions; "
                     "pass --scaffold-existing to add placeholders)")

    # lib/: shared placeholders, architecture placeholders, folders.
    for rel, section in (SHARED_FILES if scaffold else []):
        overlay.write_new(rel, dart_placeholder(rel, "shared-foundation.md", section, args.arch))
    layout = ARCH_LAYOUT[args.arch] if scaffold else {"files": [], "dirs": [], "feature_dirs": []}
    for rel in layout["files"]:
        overlay.write_new(rel, dart_placeholder(rel, args.arch + ".md", "Example: Login → Home", args.arch))
    for rel in layout["dirs"]:
        overlay.mkdir(rel)
    for feature in features:
        for pattern in layout["feature_dirs"]:
            overlay.mkdir(pattern.format(f=feature))

    # main.dart: replace only flutter create's default (or write if missing).
    main_rel = "lib/main.dart"
    main_path = overlay.path(main_rel)
    main_text = open(main_path).read() if os.path.exists(main_path) else None
    if main_text is None or is_default_main(main_text):
        overlay.write_new("lib/app/placeholder_app.dart", placeholder_app(name, args.arch))
        if main_text is None:
            overlay.write_new(main_rel, placeholder_main(name, args.arch))
        else:
            overlay.replace(main_rel, placeholder_main(name, args.arch))

        # Smoke tests for the placeholder app (only while it exists).
        test_rel = "test/widget_test.dart"
        test_path = overlay.path(test_rel)
        if os.path.exists(test_path):
            with open(test_path) as fh:
                if is_default_widget_test(fh.read()):
                    overlay.replace(test_rel, placeholder_widget_test(name))
                else:
                    overlay.skipped.append(test_rel)
        else:
            overlay.write_new(test_rel, placeholder_widget_test(name))
        overlay.write_new("integration_test/app_smoke_test.dart", placeholder_integration_test(name))
    else:
        overlay.skipped.append(main_rel)
    overlay.mkdir("integration_test")
    overlay.write_new("test_driver/integration_test.dart", DRIVER)

    # Report.
    rel_root = os.path.relpath(root)
    print("\nFlutter project ready at %s (arch: %s, features: %s)" % (root, args.arch, ", ".join(features) or "none"))
    print("Created %d files, replaced %d, skipped %d existing." % (
        len(overlay.created), len(overlay.replaced), len(overlay.skipped)))
    for rel in overlay.replaced:
        print("  replaced: " + rel)
    for rel in overlay.skipped:
        print("  kept existing: " + rel)
    for note in notes:
        print("  note: " + note)
    deps = ", ".join("%s %s" % p for p in COMMON_DEPS + ARCH_DEPS[args.arch])
    dev = ", ".join("%s %s" % p for p in COMMON_DEV_DEPS + ARCH_DEV_DEPS[args.arch])
    print("\nPinned dependencies: " + deps)
    print("Pinned dev dependencies: " + dev + ", integration_test (sdk), flutter_driver (sdk)")
    print("""
Next steps:
  1. ASK THE USER before downloading packages, then:  cd "{root}" && flutter pub get
     (flutter test / build / run also download packages if pub get has not run.)
  2. Phase 4.1: replace the placeholders with references/flutter/shared-foundation.md and {arch}.md
     (tokens from Design_System.md); copy HTML_Analysis/MockData/*.json to assets/mockdata/,
     icons to assets/icons/, TTF/OTF fonts to fonts/ and uncomment the fonts block in pubspec.yaml.
     Then delete lib/app/placeholder_app.dart and the smoke tests that import it.
  3. Verify:
       flutter analyze
       flutter test
       flutter build ios --simulator --debug --dart-define=USE_MOCK_API=true --dart-define=UI_TESTING=true
       flutter build apk --debug --dart-define=USE_MOCK_API=true --dart-define=UI_TESTING=true
       flutter run -d <device-id> --dart-define=USE_MOCK_API=true [--dart-define=START_ROUTE=/home]
       flutter test integration_test -d <device-id>
""".format(root=rel_root if not rel_root.startswith("..") else root, arch=args.arch))


if __name__ == "__main__":
    main()
