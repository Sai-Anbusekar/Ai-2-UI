#!/usr/bin/env python3
"""Create a Compose Multiplatform (Android + iOS) project for amber-ai-2-ui.

Templates written without a build; verified on first project build (v2.0.0).

The Kotlin, Gradle, manifest, resource and Swift files come from the android-kmp
architecture references (single source of truth). Every fenced code block whose
first line is a `File:` header is written to disk:

  // File: core/network/Endpoint.kt                -> composeApp/src/commonMain/kotlin/<pkg>/core/network/Endpoint.kt
  // File: androidMain:MainActivity.kt             -> composeApp/src/androidMain/kotlin/<pkg>/MainActivity.kt
  // File: /settings.gradle.kts                    -> <project>/settings.gradle.kts
  // Also: androidInstrumentedTest:<path>          (second line) same content written there too

Sources: PLATFORM.md (build files), shared-foundation.md, then <arch>.md (later
blocks for the same path win, e.g. clean-mvvm's App.kt). In templates,
`com.example.demo` and `DemoApp` are replaced by --package and --name.

This script itself writes the iosApp Xcode project (synchronized folders, a
"Compile Kotlin Framework" Run Script phase calling
`./gradlew :composeApp:embedAndSignAppleFrameworkForXcode`, FRAMEWORK_SEARCH_PATHS,
OTHER_LDFLAGS -framework ComposeApp), the asset catalog, a minimal gradlew
launcher, .gitignore and local.properties.

Never overwrites existing files (sources, build files). `--force-xcodeproj`
rewrites only iosApp.xcodeproj. Nothing is downloaded and nothing is built.

Usage:
  python3 create_project.py --name ShopApp --package com.example.shop --dir <out>/Application \
      [--arch mvvm|mvi|clean-mvvm] [--features "Login,Home,Profile"] [--bundle-id com.example.shop] \
      [--ios 16.0] [--wrapper-from <existing gradle project>] [--force-xcodeproj] [--dry-run]

Result: <dir>/<Name>/ (Gradle root) with composeApp/ and iosApp/.
Stdlib only; Python 3.9+.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TEMPLATES = os.path.normpath(os.path.join(
    HERE, "..", "..", "..", "skills", "architecture-patterns", "references", "android-kmp"))

SAMPLE_PACKAGE = "com.example.demo"
SAMPLE_NAME = "DemoApp"
SOURCE_SETS = {"commonMain", "androidMain", "iosMain", "commonTest", "iosTest", "androidInstrumentedTest",
               "androidUnitTest", "appleMain", "nativeMain"}

FEATURE_DIRS = {
    "mvvm": ("features", ["ui", "viewmodel", "model"]),
    "mvi": ("features", ["ui", "contract", "viewmodel"]),
    "clean-mvvm": ("presentation", ["ui", "viewmodel"]),
}

KOTLIN_KEYWORDS = {"as", "break", "class", "continue", "do", "else", "false", "for", "fun", "if", "in",
                   "interface", "is", "null", "object", "package", "return", "super", "this", "throw",
                   "true", "try", "typealias", "typeof", "val", "var", "when", "while"}

HEADER_RE = re.compile(r"^\s*(?://|#|<!--)\s*File:\s*(\S+)\s*(?:-->)?\s*$")
ALSO_RE = re.compile(r"^\s*//\s*Also:\s*(\S+)\s*$")
FENCE_RE = re.compile(r"^```[A-Za-z0-9_+-]*\n(.*?)^```", re.S | re.M)


# --------------------------------------------------------------------------- templates

def parse_templates(markdown):
    """Yield (header_paths, body) for every fenced block that starts with a File: header."""
    for match in FENCE_RE.finditer(markdown):
        lines = match.group(1).split("\n")
        if not lines:
            continue
        header = HEADER_RE.match(lines[0])
        if not header:
            continue
        paths = [header.group(1)]
        rest = lines[1:]
        while rest and ALSO_RE.match(rest[0]):
            paths.append(ALSO_RE.match(rest[0]).group(1))
            rest = rest[1:]
        body = "\n".join(rest).rstrip("\n") + "\n"
        yield paths, body


def resolve(header_path, package_path):
    """Map a header path to a project-relative path."""
    if header_path.startswith("/"):
        return header_path.lstrip("/")
    source_set, sep, rest = header_path.partition(":")
    if sep and source_set in SOURCE_SETS:
        return "composeApp/src/%s/kotlin/%s/%s" % (source_set, package_path, rest)
    if sep:
        raise ValueError("Unknown source set in header: %s" % header_path)
    return "composeApp/src/commonMain/kotlin/%s/%s" % (package_path, header_path)


def collect_files(templates_dir, arch, package, name):
    package_path = package.replace(".", "/")
    files = {}
    for doc in ("PLATFORM.md", "shared-foundation.md", arch + ".md"):
        path = os.path.join(templates_dir, doc)
        if not os.path.exists(path):
            sys.exit("Template reference not found: %s" % path)
        with open(path, encoding="utf-8") as fh:
            markdown = fh.read()
        for paths, body in parse_templates(markdown):
            body = body.replace(SAMPLE_PACKAGE, package).replace(SAMPLE_NAME, name)
            for header_path in paths:
                files[resolve(header_path, package_path)] = body
    return files


# --------------------------------------------------------------------------- Xcode project (adapted from scripts/create_xcode_project.py)

def oid(*parts):
    return hashlib.md5("/".join(parts).encode()).hexdigest()[:24].upper()


def q(value):
    """Quote a pbxproj string when needed."""
    if re.match(r"^[A-Za-z0-9_./]+$", value):
        return value
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def settings_block(settings, indent):
    pad = "\t" * indent
    lines = []
    for key in sorted(settings):
        value = settings[key]
        if isinstance(value, list):
            items = "".join("%s\t%s,\n" % (pad, q(v)) for v in value)
            lines.append("%s%s = (\n%s%s);\n" % (pad, key, items, pad))
        else:
            lines.append("%s%s = %s;\n" % (pad, key, q(str(value))))
    return "".join(lines)


PROJECT_COMMON = {
    "ALWAYS_SEARCH_USER_PATHS": "NO",
    "ASSETCATALOG_COMPILER_GENERATE_SWIFT_ASSET_SYMBOL_EXTENSIONS": "YES",
    "CLANG_ANALYZER_NONNULL": "YES",
    "CLANG_CXX_LANGUAGE_STANDARD": "gnu++20",
    "CLANG_ENABLE_MODULES": "YES",
    "CLANG_ENABLE_OBJC_ARC": "YES",
    "CLANG_ENABLE_OBJC_WEAK": "YES",
    "CLANG_WARN_BLOCK_CAPTURE_AUTORELEASING": "YES",
    "CLANG_WARN_BOOL_CONVERSION": "YES",
    "CLANG_WARN_COMMA": "YES",
    "CLANG_WARN_CONSTANT_CONVERSION": "YES",
    "CLANG_WARN_DOCUMENTATION_COMMENTS": "YES",
    "CLANG_WARN_EMPTY_BODY": "YES",
    "CLANG_WARN_ENUM_CONVERSION": "YES",
    "CLANG_WARN_INFINITE_RECURSION": "YES",
    "CLANG_WARN_INT_CONVERSION": "YES",
    "CLANG_WARN_UNREACHABLE_CODE": "YES",
    "CLANG_WARN__DUPLICATE_METHOD_MATCH": "YES",
    "COPY_PHASE_STRIP": "NO",
    "ENABLE_STRICT_OBJC_MSGSEND": "YES",
    # Gradle (Run Script phase) writes outside the sandbox.
    "ENABLE_USER_SCRIPT_SANDBOXING": "NO",
    "GCC_C_LANGUAGE_STANDARD": "gnu17",
    "GCC_NO_COMMON_BLOCKS": "YES",
    "GCC_WARN_64_TO_32_BIT_CONVERSION": "YES",
    "GCC_WARN_ABOUT_RETURN_TYPE": "YES_ERROR",
    "GCC_WARN_UNDECLARED_SELECTOR": "YES",
    "GCC_WARN_UNINITIALIZED_AUTOS": "YES_AGGRESSIVE",
    "GCC_WARN_UNUSED_FUNCTION": "YES",
    "GCC_WARN_UNUSED_VARIABLE": "YES",
    "LOCALIZATION_PREFERS_STRING_CATALOGS": "YES",
    "MTL_FAST_MATH": "YES",
    "SDKROOT": "iphoneos",
}

PROJECT_DEBUG = {
    "DEBUG_INFORMATION_FORMAT": "dwarf",
    "ENABLE_TESTABILITY": "YES",
    "GCC_DYNAMIC_NO_PIC": "NO",
    "GCC_OPTIMIZATION_LEVEL": "0",
    "GCC_PREPROCESSOR_DEFINITIONS": ["DEBUG=1", "$(inherited)"],
    "MTL_ENABLE_DEBUG_INFO": "INCLUDE_SOURCE",
    "ONLY_ACTIVE_ARCH": "YES",
    "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "DEBUG $(inherited)",
    "SWIFT_OPTIMIZATION_LEVEL": "-Onone",
}

PROJECT_RELEASE = {
    "DEBUG_INFORMATION_FORMAT": "dwarf-with-dsym",
    "ENABLE_NS_ASSERTIONS": "NO",
    "MTL_ENABLE_DEBUG_INFO": "NO",
    "SWIFT_COMPILATION_MODE": "wholemodule",
    "VALIDATE_PRODUCT": "YES",
}

KOTLIN_SCRIPT = """if [ "YES" = "$OVERRIDE_KOTLIN_BUILD_IDE_SUPPORTED" ]; then
  echo "Skipping Gradle build task invocation due to OVERRIDE_KOTLIN_BUILD_IDE_SUPPORTED environment variable set to \\"YES\\""
  exit 0
fi
if [ -z "$JAVA_HOME" ]; then
  for candidate in "$(/usr/libexec/java_home -v 17 2>/dev/null)" /opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home "/Applications/Android Studio.app/Contents/jbr/Contents/Home"; do
    if [ -n "$candidate" ] && [ -x "$candidate/bin/java" ]; then
      export JAVA_HOME="$candidate"
      break
    fi
  done
fi
cd "$SRCROOT/.."
./gradlew :composeApp:embedAndSignAppleFrameworkForXcode
"""

APP_TARGET = "iosApp"
UI_TARGET = "iosAppUITests"


def build_pbxproj(name, bundle_id, ios):
    seed = name + "|" + bundle_id
    targets = [("app", APP_TARGET), ("ui", UI_TARGET)]
    ids = {
        "project": oid(seed, "project"),
        "main_group": oid(seed, "maingroup"),
        "products_group": oid(seed, "products"),
        "project_cfg_list": oid(seed, "project", "cfglist"),
        "project_debug": oid(seed, "project", "Debug"),
        "project_release": oid(seed, "project", "Release"),
        "kotlin_script": oid(seed, "kotlin", "script"),
    }
    for kind, tname in targets:
        for key in ("target", "product", "group", "sources", "frameworks", "resources", "cfglist",
                    "Debug", "Release", "dep", "proxy"):
            ids["%s_%s" % (kind, key)] = oid(seed, tname, key)

    product_names = {"app": name, "ui": UI_TARGET}

    def target_settings(kind):
        common = {
            "CODE_SIGN_STYLE": "Automatic",
            "CURRENT_PROJECT_VERSION": "1",
            "GENERATE_INFOPLIST_FILE": "YES",
            "IPHONEOS_DEPLOYMENT_TARGET": ios,
            "MARKETING_VERSION": "1.0",
            "SWIFT_EMIT_LOC_STRINGS": "NO",
            "SWIFT_VERSION": "5.0",
            "TARGETED_DEVICE_FAMILY": "1",
        }
        if kind == "app":
            common.update({
                "ASSETCATALOG_COMPILER_APPICON_NAME": "AppIcon",
                "ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME": "AccentColor",
                "ENABLE_PREVIEWS": "YES",
                "ENABLE_USER_SCRIPT_SANDBOXING": "NO",
                "FRAMEWORK_SEARCH_PATHS": [
                    "$(inherited)",
                    "$(SRCROOT)/../composeApp/build/xcode-frameworks/$(CONFIGURATION)/$(SDK_NAME)",
                ],
                "INFOPLIST_FILE": "Info.plist",
                "INFOPLIST_KEY_CFBundleDisplayName": name,
                "INFOPLIST_KEY_UIApplicationSceneManifest_Generation": "YES",
                "INFOPLIST_KEY_UIApplicationSupportsIndirectInputEvents": "YES",
                "INFOPLIST_KEY_UILaunchScreen_Generation": "YES",
                "INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone": "UIInterfaceOrientationPortrait",
                "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks"],
                "OTHER_LDFLAGS": ["$(inherited)", "-framework", "ComposeApp"],
                "PRODUCT_BUNDLE_IDENTIFIER": bundle_id,
                "PRODUCT_NAME": name,
            })
        else:
            common.update({
                "PRODUCT_BUNDLE_IDENTIFIER": bundle_id + ".uitests",
                "PRODUCT_NAME": "$(TARGET_NAME)",
                "TEST_TARGET_NAME": APP_TARGET,
            })
        return common

    product_types = {
        "app": ("com.apple.product-type.application", "wrapper.application", ".app"),
        "ui": ("com.apple.product-type.bundle.ui-testing", "wrapper.cfbundle", ".xctest"),
    }

    o = []
    o.append("// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 77;\n\tobjects = {\n\n")

    o.append("/* Begin PBXContainerItemProxy section */\n")
    o.append("\t\t%s /* PBXContainerItemProxy */ = {\n\t\t\tisa = PBXContainerItemProxy;\n"
             "\t\t\tcontainerPortal = %s /* Project object */;\n\t\t\tproxyType = 1;\n"
             "\t\t\tremoteGlobalIDString = %s;\n\t\t\tremoteInfo = %s;\n\t\t};\n"
             % (ids["ui_proxy"], ids["project"], ids["app_target"], APP_TARGET))
    o.append("/* End PBXContainerItemProxy section */\n\n")

    o.append("/* Begin PBXFileReference section */\n")
    for kind, tname in targets:
        _, ftype, ext = product_types[kind]
        pname = product_names[kind]
        o.append("\t\t%s /* %s%s */ = {isa = PBXFileReference; explicitFileType = %s; includeInIndex = 0; path = %s; sourceTree = BUILT_PRODUCTS_DIR; };\n"
                 % (ids[kind + "_product"], pname, ext, ftype, q(pname + ext)))
    o.append("/* End PBXFileReference section */\n\n")

    o.append("/* Begin PBXFileSystemSynchronizedRootGroup section */\n")
    for kind, tname in targets:
        o.append("\t\t%s /* %s */ = {\n\t\t\tisa = PBXFileSystemSynchronizedRootGroup;\n\t\t\tpath = %s;\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n"
                 % (ids[kind + "_group"], tname, q(tname)))
    o.append("/* End PBXFileSystemSynchronizedRootGroup section */\n\n")

    o.append("/* Begin PBXFrameworksBuildPhase section */\n")
    for kind, _ in targets:
        o.append("\t\t%s /* Frameworks */ = {\n\t\t\tisa = PBXFrameworksBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n"
                 "\t\t\tfiles = (\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t};\n" % ids[kind + "_frameworks"])
    o.append("/* End PBXFrameworksBuildPhase section */\n\n")

    o.append("/* Begin PBXGroup section */\n")
    children = "".join("\t\t\t\t%s /* %s */,\n" % (ids[k + "_group"], t) for k, t in targets)
    o.append("\t\t%s = {\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n%s\t\t\t\t%s /* Products */,\n\t\t\t);\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n"
             % (ids["main_group"], children, ids["products_group"]))
    prods = "".join("\t\t\t\t%s /* %s%s */,\n" % (ids[k + "_product"], product_names[k], product_types[k][2]) for k, _ in targets)
    o.append("\t\t%s /* Products */ = {\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n%s\t\t\t);\n\t\t\tname = Products;\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n"
             % (ids["products_group"], prods))
    o.append("/* End PBXGroup section */\n\n")

    o.append("/* Begin PBXNativeTarget section */\n")
    for kind, tname in targets:
        deps = "" if kind == "app" else "\t\t\t\t%s /* PBXTargetDependency */,\n" % ids[kind + "_dep"]
        script = "\t\t\t\t%s /* Compile Kotlin Framework */,\n" % ids["kotlin_script"] if kind == "app" else ""
        o.append(
            "\t\t%(t)s /* %(n)s */ = {\n\t\t\tisa = PBXNativeTarget;\n"
            "\t\t\tbuildConfigurationList = %(cl)s /* Build configuration list for PBXNativeTarget \"%(n)s\" */;\n"
            "\t\t\tbuildPhases = (\n%(script)s\t\t\t\t%(s)s /* Sources */,\n\t\t\t\t%(f)s /* Frameworks */,\n\t\t\t\t%(r)s /* Resources */,\n\t\t\t);\n"
            "\t\t\tbuildRules = (\n\t\t\t);\n\t\t\tdependencies = (\n%(d)s\t\t\t);\n"
            "\t\t\tfileSystemSynchronizedGroups = (\n\t\t\t\t%(g)s /* %(n)s */,\n\t\t\t);\n"
            "\t\t\tname = %(qn)s;\n\t\t\tpackageProductDependencies = (\n\t\t\t);\n\t\t\tproductName = %(qp)s;\n"
            "\t\t\tproductReference = %(p)s /* %(pn)s%(ext)s */;\n\t\t\tproductType = \"%(pt)s\";\n\t\t};\n"
            % {"t": ids[kind + "_target"], "n": tname, "qn": q(tname), "qp": q(product_names[kind]),
               "pn": product_names[kind], "cl": ids[kind + "_cfglist"], "s": ids[kind + "_sources"],
               "f": ids[kind + "_frameworks"], "r": ids[kind + "_resources"], "d": deps, "script": script,
               "g": ids[kind + "_group"], "p": ids[kind + "_product"], "ext": product_types[kind][2],
               "pt": product_types[kind][0]})
    o.append("/* End PBXNativeTarget section */\n\n")

    attrs = "".join(
        "\t\t\t\t\t%s = {\n\t\t\t\t\t\tCreatedOnToolsVersion = 16.0;\n%s\t\t\t\t\t};\n"
        % (ids[k + "_target"], "" if k == "app" else "\t\t\t\t\t\tTestTargetID = %s;\n" % ids["app_target"])
        for k, _ in targets)
    target_list = "".join("\t\t\t\t%s /* %s */,\n" % (ids[k + "_target"], t) for k, t in targets)
    o.append("/* Begin PBXProject section */\n")
    o.append(
        "\t\t%s /* Project object */ = {\n\t\t\tisa = PBXProject;\n\t\t\tattributes = {\n"
        "\t\t\t\tBuildIndependentTargetsInParallel = 1;\n\t\t\t\tLastSwiftUpdateCheck = 1600;\n\t\t\t\tLastUpgradeCheck = 1600;\n"
        "\t\t\t\tTargetAttributes = {\n%s\t\t\t\t};\n\t\t\t};\n"
        "\t\t\tbuildConfigurationList = %s /* Build configuration list for PBXProject \"%s\" */;\n"
        "\t\t\tdevelopmentRegion = en;\n\t\t\thasScannedForEncodings = 0;\n\t\t\tknownRegions = (\n\t\t\t\ten,\n\t\t\t\tBase,\n\t\t\t);\n"
        "\t\t\tmainGroup = %s;\n\t\t\tminimizedProjectReferenceProxies = 1;\n\t\t\tpreferredProjectObjectVersion = 77;\n"
        "\t\t\tproductRefGroup = %s /* Products */;\n\t\t\tprojectDirPath = \"\";\n\t\t\tprojectRoot = \"\";\n"
        "\t\t\ttargets = (\n%s\t\t\t);\n\t\t};\n"
        % (ids["project"], attrs, ids["project_cfg_list"], APP_TARGET, ids["main_group"], ids["products_group"], target_list))
    o.append("/* End PBXProject section */\n\n")

    for section, key in (("PBXResourcesBuildPhase", "resources"), ("PBXSourcesBuildPhase", "sources")):
        label = "Resources" if key == "resources" else "Sources"
        o.append("/* Begin %s section */\n" % section)
        for kind, _ in targets:
            o.append("\t\t%s /* %s */ = {\n\t\t\tisa = %s;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t);\n"
                     "\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t};\n" % (ids[kind + "_" + key], label, section))
        o.append("/* End %s section */\n\n" % section)
        if key == "resources":
            # Sections are alphabetical in Xcode's own files; ShellScript sits between Resources and Sources.
            o.append("/* Begin PBXShellScriptBuildPhase section */\n")
            o.append(
                "\t\t%s /* Compile Kotlin Framework */ = {\n\t\t\tisa = PBXShellScriptBuildPhase;\n"
                "\t\t\talwaysOutOfDate = 1;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t);\n"
                "\t\t\tinputFileListPaths = (\n\t\t\t);\n\t\t\tinputPaths = (\n\t\t\t);\n"
                "\t\t\tname = \"Compile Kotlin Framework\";\n\t\t\toutputFileListPaths = (\n\t\t\t);\n"
                "\t\t\toutputPaths = (\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n"
                "\t\t\tshellPath = /bin/sh;\n\t\t\tshellScript = %s;\n\t\t};\n"
                % (ids["kotlin_script"], q(KOTLIN_SCRIPT)))
            o.append("/* End PBXShellScriptBuildPhase section */\n\n")

    o.append("/* Begin PBXTargetDependency section */\n")
    o.append("\t\t%s /* PBXTargetDependency */ = {\n\t\t\tisa = PBXTargetDependency;\n\t\t\ttarget = %s /* %s */;\n"
             "\t\t\ttargetProxy = %s /* PBXContainerItemProxy */;\n\t\t};\n"
             % (ids["ui_dep"], ids["app_target"], APP_TARGET, ids["ui_proxy"]))
    o.append("/* End PBXTargetDependency section */\n\n")

    o.append("/* Begin XCBuildConfiguration section */\n")
    for config, extra in (("Debug", PROJECT_DEBUG), ("Release", PROJECT_RELEASE)):
        s = dict(PROJECT_COMMON)
        s.update(extra)
        s["IPHONEOS_DEPLOYMENT_TARGET"] = ios
        o.append("\t\t%s /* %s */ = {\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {\n%s\t\t\t};\n\t\t\tname = %s;\n\t\t};\n"
                 % (ids["project_" + config.lower()], config, settings_block(s, 4), config))
    for kind, _ in targets:
        for config in ("Debug", "Release"):
            o.append("\t\t%s /* %s */ = {\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {\n%s\t\t\t};\n\t\t\tname = %s;\n\t\t};\n"
                     % (ids[kind + "_" + config], config, settings_block(target_settings(kind), 4), config))
    o.append("/* End XCBuildConfiguration section */\n\n")

    o.append("/* Begin XCConfigurationList section */\n")
    lists = [("project_cfg_list", "project_debug", "project_release", 'PBXProject "%s"' % APP_TARGET)]
    lists += [(k + "_cfglist", k + "_Debug", k + "_Release", 'PBXNativeTarget "%s"' % t) for k, t in targets]
    for lst, dbg, rel, label in lists:
        o.append("\t\t%s /* Build configuration list for %s */ = {\n\t\t\tisa = XCConfigurationList;\n\t\t\tbuildConfigurations = (\n"
                 "\t\t\t\t%s /* Debug */,\n\t\t\t\t%s /* Release */,\n\t\t\t);\n\t\t\tdefaultConfigurationIsVisible = 0;\n"
                 "\t\t\tdefaultConfigurationName = Release;\n\t\t};\n" % (ids[lst], label, ids[dbg], ids[rel]))
    o.append("/* End XCConfigurationList section */\n")
    o.append("\t};\n\trootObject = %s /* Project object */;\n}\n" % ids["project"])
    return "".join(o), ids


def build_scheme(name, ids):
    app = ('<BuildableReference BuildableIdentifier = "primary" BlueprintIdentifier = "%s" '
           'BuildableName = "%s.app" BlueprintName = "%s" ReferencedContainer = "container:iosApp.xcodeproj"></BuildableReference>'
           % (ids["app_target"], name, APP_TARGET))
    ui = ('<BuildableReference BuildableIdentifier = "primary" BlueprintIdentifier = "%s" '
          'BuildableName = "%s.xctest" BlueprintName = "%s" ReferencedContainer = "container:iosApp.xcodeproj"></BuildableReference>'
          % (ids["ui_target"], UI_TARGET, UI_TARGET))
    return """<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion = "1600" version = "1.7">
   <BuildAction parallelizeBuildables = "YES" buildImplicitDependencies = "YES">
      <BuildActionEntries>
         <BuildActionEntry buildForTesting = "YES" buildForRunning = "YES" buildForProfiling = "YES" buildForArchiving = "YES" buildForAnalyzing = "YES">
            %(app)s
         </BuildActionEntry>
      </BuildActionEntries>
   </BuildAction>
   <TestAction buildConfiguration = "Debug" selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB" shouldUseLaunchSchemeArgsEnv = "YES" shouldAutocreateTestPlan = "YES">
      <Testables>
         <TestableReference skipped = "NO" parallelizable = "NO">
            %(ui)s
         </TestableReference>
      </Testables>
   </TestAction>
   <LaunchAction buildConfiguration = "Debug" selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB" launchStyle = "0" useCustomWorkingDirectory = "NO" ignoresPersistentStateOnLaunch = "NO" debugDocumentVersioning = "YES" debugServiceExtension = "internal" allowLocationSimulation = "YES">
      <BuildableProductRunnable runnableDebuggingMode = "0">
         %(app)s
      </BuildableProductRunnable>
      <CommandLineArguments>
         <CommandLineArgument argument = "-use-mock-api" isEnabled = "NO"></CommandLineArgument>
         <CommandLineArgument argument = "-start-route home" isEnabled = "NO"></CommandLineArgument>
      </CommandLineArguments>
   </LaunchAction>
   <ProfileAction buildConfiguration = "Release" shouldUseLaunchSchemeArgsEnv = "YES" savedToolIdentifier = "" useCustomWorkingDirectory = "NO" debugDocumentVersioning = "YES">
      <BuildableProductRunnable runnableDebuggingMode = "0">
         %(app)s
      </BuildableProductRunnable>
   </ProfileAction>
   <AnalyzeAction buildConfiguration = "Debug"></AnalyzeAction>
   <ArchiveAction buildConfiguration = "Release" revealArchiveInOrganizer = "YES"></ArchiveAction>
</Scheme>
""" % {"app": app, "ui": ui}


# --------------------------------------------------------------------------- other generated files

GRADLEW = """#!/bin/sh
# Minimal Gradle wrapper launcher written by amber-ai-2-ui create_project.py.
# It runs gradle/wrapper/gradle-wrapper.jar, which is NOT generated: see PLATFORM.md "Gradle wrapper"
# (copy it with --wrapper-from, or run `gradle wrapper` from the cached distribution, with the user's consent).
APP_HOME=$(cd "$(dirname "$0")" && pwd -P) || exit 1
JAR="$APP_HOME/gradle/wrapper/gradle-wrapper.jar"
if [ ! -f "$JAR" ]; then
  echo "error: $JAR is missing. See PLATFORM.md 'Gradle wrapper' (needs the user's consent)." >&2
  exit 1
fi
if [ -n "$JAVA_HOME" ]; then
  JAVACMD="$JAVA_HOME/bin/java"
else
  JAVACMD=java
fi
exec "$JAVACMD" -Xmx64m -Xms64m -Dorg.gradle.appname=gradlew -classpath "$JAR" org.gradle.wrapper.GradleWrapperMain "$@"
"""

GITIGNORE = """*.iml
.gradle/
.kotlin/
.idea/
build/
captures/
local.properties
.DS_Store
xcuserdata/
*.xcuserstate
iosApp/build/
"""


def asset_catalog_files():
    info = {"author": "xcode", "version": 1}
    base = "iosApp/iosApp/Assets.xcassets"
    return {
        base + "/Contents.json": json.dumps({"info": info}, indent=2) + "\n",
        base + "/AccentColor.colorset/Contents.json": json.dumps({"colors": [{"idiom": "universal"}], "info": info}, indent=2) + "\n",
        base + "/AppIcon.appiconset/Contents.json": json.dumps(
            {"images": [{"idiom": "universal", "platform": "ios", "size": "1024x1024"}], "info": info}, indent=2) + "\n",
    }


def feature_package(feature):
    return re.sub(r"[^a-z0-9]", "", feature.lower())


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="App name, e.g. ShopApp (letters/digits, starts with a letter)")
    ap.add_argument("--package", required=True, help="Kotlin package and Android applicationId, e.g. com.example.shop")
    ap.add_argument("--dir", required=True, help="Folder that will contain <Name>/")
    ap.add_argument("--arch", choices=sorted(FEATURE_DIRS), default="mvvm")
    ap.add_argument("--features", default="Login,Home", help="Comma-separated UpperCamelCase feature names")
    ap.add_argument("--bundle-id", help="iOS bundle identifier (default: --package)")
    ap.add_argument("--ios", default="16.0", help="iOS deployment target (default 16.0)")
    ap.add_argument("--templates", default=DEFAULT_TEMPLATES, help="android-kmp references folder (default: plugin's)")
    ap.add_argument("--wrapper-from", help="Existing Gradle project to copy gradlew, gradlew.bat and gradle-wrapper.jar from")
    ap.add_argument("--force-xcodeproj", action="store_true", help="Rewrite iosApp.xcodeproj (sources are never overwritten)")
    ap.add_argument("--dry-run", action="store_true", help="List what would be written")
    args = ap.parse_args()

    if not re.match(r"^[A-Za-z][A-Za-z0-9]*$", args.name):
        sys.exit("--name must start with a letter and contain only letters and digits")
    segments = args.package.split(".")
    if len(segments) < 2 or not all(re.match(r"^[a-z][a-z0-9_]*$", s) for s in segments):
        sys.exit("--package must be lowercase dotted segments, e.g. com.example.shop")
    if any(s in KOTLIN_KEYWORDS for s in segments):
        sys.exit("--package segments must not be Kotlin keywords (%s)" % ", ".join(s for s in segments if s in KOTLIN_KEYWORDS))
    bundle_id = args.bundle_id or args.package
    features = [f.strip() for f in args.features.split(",") if f.strip()]
    for feature in features:
        if not re.match(r"^[A-Z][A-Za-z0-9]*$", feature):
            sys.exit("Feature names must be UpperCamelCase: %r" % feature)

    root = os.path.join(os.path.abspath(args.dir), args.name)
    files = collect_files(args.templates, args.arch, args.package, args.name)
    files.update(asset_catalog_files())
    files[".gitignore"] = GITIGNORE
    sdk = os.environ.get("ANDROID_HOME") or os.path.expanduser("~/Library/Android/sdk")
    if os.path.isdir(sdk):
        files["local.properties"] = "sdk.dir=%s\n" % sdk

    package_path = args.package.replace(".", "/")
    feature_root, feature_subdirs = FEATURE_DIRS[args.arch]
    dirs = ["composeApp/src/commonMain/composeResources/font",
            "composeApp/src/commonMain/composeResources/drawable",
            "composeApp/src/commonMain/composeResources/files/mockdata"]
    for feature in features:
        for sub in feature_subdirs:
            dirs.append("composeApp/src/commonMain/kotlin/%s/%s/%s/%s" % (package_path, feature_root, feature_package(feature), sub))

    written, skipped = [], []
    for rel in sorted(files):
        path = os.path.join(root, rel)
        if os.path.exists(path):
            skipped.append(rel)
            continue
        written.append(rel)
        if args.dry_run:
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(files[rel])

    # Xcode project
    proj = os.path.join(root, "iosApp", "iosApp.xcodeproj")
    pbx_path = os.path.join(proj, "project.pbxproj")
    if os.path.exists(pbx_path) and not args.force_xcodeproj:
        skipped.append("iosApp/iosApp.xcodeproj (use --force-xcodeproj to rewrite)")
    else:
        pbx, ids = build_pbxproj(args.name, bundle_id, args.ios)
        written.append("iosApp/iosApp.xcodeproj")
        if not args.dry_run:
            os.makedirs(os.path.join(proj, "project.xcworkspace"), exist_ok=True)
            os.makedirs(os.path.join(proj, "xcshareddata", "xcschemes"), exist_ok=True)
            with open(pbx_path, "w") as fh:
                fh.write(pbx)
            with open(os.path.join(proj, "project.xcworkspace", "contents.xcworkspacedata"), "w") as fh:
                fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<Workspace version = "1.0">\n'
                         '   <FileRef location = "self:">\n   </FileRef>\n</Workspace>\n')
            with open(os.path.join(proj, "xcshareddata", "xcschemes", APP_TARGET + ".xcscheme"), "w") as fh:
                fh.write(build_scheme(args.name, ids))

    if not args.dry_run:
        for d in dirs:
            os.makedirs(os.path.join(root, d), exist_ok=True)

    # Gradle wrapper launcher / jar
    wrapper_jar = os.path.join(root, "gradle", "wrapper", "gradle-wrapper.jar")
    if args.wrapper_from:
        src = os.path.abspath(args.wrapper_from)
        for rel in ("gradlew", "gradlew.bat", "gradle/wrapper/gradle-wrapper.jar"):
            source, target = os.path.join(src, rel), os.path.join(root, rel)
            if not os.path.exists(source):
                print("warning: %s not found in --wrapper-from" % rel, file=sys.stderr)
            elif os.path.exists(target):
                skipped.append(rel)
            else:
                written.append(rel + " (copied)")
                if not args.dry_run:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copy2(source, target)
    gradlew = os.path.join(root, "gradlew")
    if not os.path.exists(gradlew):
        written.append("gradlew (minimal launcher)")
        if not args.dry_run:
            with open(gradlew, "w") as fh:
                fh.write(GRADLEW)
    if not args.dry_run and os.path.exists(gradlew):
        os.chmod(gradlew, os.stat(gradlew).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    # Report
    print("%s Compose Multiplatform project (%s) at %s" % ("Would create" if args.dry_run else "Created", args.arch, root))
    print("  written: %d files, skipped (already existed): %d" % (len(written), len(skipped)))
    for rel in skipped:
        print("  skipped %s" % rel)
    if args.dry_run:
        for rel in written:
            print("  + %s" % rel)

    cached = sorted(glob.glob(os.path.expanduser("~/.gradle/wrapper/dists/gradle-8.14.3-bin/*/gradle-8.14.3/bin/gradle")))
    print("\nNext steps (Phase 3; nothing has been downloaded or built):")
    step = 1
    if not os.path.exists(wrapper_jar):
        print("%d. Gradle wrapper jar is missing. With the user's consent, either:" % step)
        print("     python3 %s ... --wrapper-from <existing Gradle project>" % os.path.basename(__file__))
        if cached:
            print("     or offline from the cached distribution, in an empty folder:")
            print("       %s wrapper --gradle-version 8.14.3   (then copy gradlew, gradlew.bat, gradle/wrapper/gradle-wrapper.jar)" % cached[0])
        else:
            print("     or download Gradle 8.14.3 (about 130 MB) and run `gradle wrapper --gradle-version 8.14.3`.")
        step += 1
    print("%d. First build downloads dependencies (about 1-1.5 GB, ~/.gradle) and the Kotlin/Native toolchain"
          " (about 0.6-1 GB, ~/.konan). Ask first and check `df -h ~`." % step)
    step += 1
    print("%d. export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home   (JDK 17)" % step)
    step += 1
    print("%d. Build and test:" % step)
    print("     cd %s" % root)
    print("     ./gradlew :composeApp:assembleDebug")
    print("     ./gradlew :composeApp:testDebugUnitTest :composeApp:iosSimulatorArm64Test")
    print("     ./gradlew :composeApp:connectedAndroidTest        (emulator/device running)")
    print("     xcodebuild -project iosApp/iosApp.xcodeproj -scheme iosApp -destination 'id=<UDID>' -derivedDataPath <out>/.build build")
    print("   iOS app: <out>/.build/Build/Products/Debug-iphonesimulator/%s.app  bundle id %s" % (args.name, bundle_id))
    print("   Android: adb shell am start -n %s/%s.MainActivity --ez use_mock_api true --es start_route home" % (args.package, args.package))


if __name__ == "__main__":
    main()
