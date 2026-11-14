#!/usr/bin/env python3
"""Create a new, buildable SwiftUI or UIKit iOS Xcode project without Xcode's GUI.

The project uses file-system-synchronized folders (Xcode 16+, objectVersion 77):
any .swift file or asset you drop into <Name>/, <Name>Tests/ or <Name>UITests/
is part of the target automatically. Nobody has to edit project.pbxproj when
adding files, which lets several agents write features in parallel safely.

Creates:
  <dir>/<Name>.xcodeproj/project.pbxproj
  <dir>/<Name>.xcodeproj/xcshareddata/xcschemes/<Name>.xcscheme
  <dir>/<Name>/App/<Name>App.swift          (--ui swiftui: placeholder root view, replace it)
  <dir>/<Name>/App/AppDelegate.swift        (--ui uikit: @main, scene configuration in code)
  <dir>/<Name>/App/SceneDelegate.swift      (--ui uikit: programmatic window, placeholder root VC)
  <dir>/Config/<Name>-Info.plist            (--ui uikit: Info.plist fragment with the scene manifest)
  <dir>/<Name>/Resources/Assets.xcassets    (AppIcon, AccentColor)
  <dir>/<Name>/Resources/Fonts/             (drop .ttf/.otf here)
  <dir>/<Name>Tests/  and/or  <dir>/<Name>UITests/   (if requested)

Usage:
  python3 create_xcode_project.py --name ShopApp --bundle-id com.acme.shop \
      --dir ./GeneratedMobileApp/Application [--unit-tests] [--ui-tests] \
      [--ios 17.0] [--testing xctest|swift-testing] [--ui swiftui|uikit] \
      [--info-key NSCameraUsageDescription="Scan receipts with the camera" ...]

--ui uikit keeps GENERATE_INFOPLIST_FILE = YES and
INFOPLIST_KEY_UIApplicationSceneManifest_Generation = YES, and additionally sets
INFOPLIST_FILE = Config/<Name>-Info.plist. Xcode merges that fragment (which
holds UIApplicationSceneManifest with UISceneDelegateClassName =
$(PRODUCT_MODULE_NAME).SceneDelegate, the same approach as Xcode's own UIKit
template) into the generated Info.plist. The fragment lives OUTSIDE the
synchronized <Name>/ folder, so it is never copied as a bundle resource and no
membership exception is needed. AppDelegate also returns the scene
configuration in code (delegateClass = SceneDelegate.self) as a second guarantee.

--info-key KEY=VALUE (repeatable, both UI modes) adds INFOPLIST_KEY_<KEY> = VALUE
to the app target (KEY may be given with or without the INFOPLIST_KEY_ prefix).
Only keys Xcode knows how to generate work this way (privacy usage descriptions
such as NSCameraUsageDescription, NSPhotoLibraryUsageDescription,
NSLocationWhenInUseUsageDescription, NSMicrophoneUsageDescription,
NSFaceIDUsageDescription, ...). Other keys belong in an Info.plist fragment.
Without --ui uikit and --info-key the output is identical to earlier versions.

Stdlib only; Python 3.9+. Requires Xcode 16 or newer to open/build.
"""
import argparse
import hashlib
import json
import os
import re
import sys


def oid(*parts):
    return hashlib.md5("/".join(parts).encode()).hexdigest()[:24].upper()


def q(value):
    """Quote a pbxproj string when needed."""
    if re.match(r"^[A-Za-z0-9_./]+$", value):
        return value
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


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
    "ENABLE_USER_SCRIPT_SANDBOXING": "YES",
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


def build_pbxproj(name, bundle_id, ios, unit, ui, ui_framework="swiftui", info_keys=None):
    targets = [("app", name)]
    if unit:
        targets.append(("unit", name + "Tests"))
    if ui:
        targets.append(("ui", name + "UITests"))
    info_keys = info_keys or {}

    ids = {
        "project": oid(name, "project"),
        "main_group": oid(name, "maingroup"),
        "products_group": oid(name, "products"),
        "project_cfg_list": oid(name, "project", "cfglist"),
        "project_debug": oid(name, "project", "Debug"),
        "project_release": oid(name, "project", "Release"),
    }
    for kind, tname in targets:
        for key in ("target", "product", "group", "sources", "frameworks", "resources", "cfglist", "Debug", "Release", "dep", "proxy"):
            ids["%s_%s" % (kind, key)] = oid(name, tname, key)

    def target_settings(kind, tname, config):
        common = {
            "CODE_SIGN_STYLE": "Automatic",
            "CURRENT_PROJECT_VERSION": "1",
            "GENERATE_INFOPLIST_FILE": "YES",
            "IPHONEOS_DEPLOYMENT_TARGET": ios,
            "MARKETING_VERSION": "1.0",
            "PRODUCT_NAME": "$(TARGET_NAME)",
            "SWIFT_EMIT_LOC_STRINGS": "NO" if kind != "app" else "YES",
            "SWIFT_VERSION": "5.0",
            "TARGETED_DEVICE_FAMILY": "1",
        }
        if kind == "app":
            common.update({
                "ASSETCATALOG_COMPILER_APPICON_NAME": "AppIcon",
                "ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME": "AccentColor",
                "ENABLE_PREVIEWS": "YES",
                "INFOPLIST_KEY_UIApplicationSceneManifest_Generation": "YES",
                "INFOPLIST_KEY_UIApplicationSupportsIndirectInputEvents": "YES",
                "INFOPLIST_KEY_UILaunchScreen_Generation": "YES",
                "INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone": "UIInterfaceOrientationPortrait",
                "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks"],
                "PRODUCT_BUNDLE_IDENTIFIER": bundle_id,
            })
            if ui_framework == "uikit":
                # Merged with the generated Info.plist (scene manifest -> SceneDelegate).
                common["INFOPLIST_FILE"] = "Config/%s-Info.plist" % name
            for key, value in info_keys.items():
                common["INFOPLIST_KEY_" + key] = value
        elif kind == "unit":
            common.update({
                "BUNDLE_LOADER": "$(TEST_HOST)",
                "PRODUCT_BUNDLE_IDENTIFIER": bundle_id + ".tests",
                "TEST_HOST": "$(BUILT_PRODUCTS_DIR)/%s.app/$(BUNDLE_EXECUTABLE_FOLDER_PATH)/%s" % (name, name),
            })
        else:
            common.update({
                "PRODUCT_BUNDLE_IDENTIFIER": bundle_id + ".uitests",
                "TEST_TARGET_NAME": name,
            })
        return common

    product_types = {
        "app": ("com.apple.product-type.application", "wrapper.application", ".app"),
        "unit": ("com.apple.product-type.bundle.unit-test", "wrapper.cfbundle", ".xctest"),
        "ui": ("com.apple.product-type.bundle.ui-testing", "wrapper.cfbundle", ".xctest"),
    }

    o = []
    o.append("// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 77;\n\tobjects = {\n\n")

    if unit or ui:
        o.append("/* Begin PBXContainerItemProxy section */\n")
        for kind, tname in targets[1:]:
            o.append("\t\t%s /* PBXContainerItemProxy */ = {\n\t\t\tisa = PBXContainerItemProxy;\n"
                     "\t\t\tcontainerPortal = %s /* Project object */;\n\t\t\tproxyType = 1;\n"
                     "\t\t\tremoteGlobalIDString = %s;\n\t\t\tremoteInfo = %s;\n\t\t};\n"
                     % (ids[kind + "_proxy"], ids["project"], ids["app_target"], q(name)))
        o.append("/* End PBXContainerItemProxy section */\n\n")

    o.append("/* Begin PBXFileReference section */\n")
    for kind, tname in targets:
        _, ftype, ext = product_types[kind]
        o.append("\t\t%s /* %s%s */ = {isa = PBXFileReference; explicitFileType = %s; includeInIndex = 0; path = %s; sourceTree = BUILT_PRODUCTS_DIR; };\n"
                 % (ids[kind + "_product"], tname, ext, ftype, q(tname + ext)))
    o.append("/* End PBXFileReference section */\n\n")

    o.append("/* Begin PBXFileSystemSynchronizedRootGroup section */\n")
    for kind, tname in targets:
        o.append("\t\t%s /* %s */ = {\n\t\t\tisa = PBXFileSystemSynchronizedRootGroup;\n\t\t\tpath = %s;\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n"
                 % (ids[kind + "_group"], tname, q(tname)))
    o.append("/* End PBXFileSystemSynchronizedRootGroup section */\n\n")

    o.append("/* Begin PBXFrameworksBuildPhase section */\n")
    for kind, tname in targets:
        o.append("\t\t%s /* Frameworks */ = {\n\t\t\tisa = PBXFrameworksBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n"
                 "\t\t\tfiles = (\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t};\n" % ids[kind + "_frameworks"])
    o.append("/* End PBXFrameworksBuildPhase section */\n\n")

    o.append("/* Begin PBXGroup section */\n")
    children = "".join("\t\t\t\t%s /* %s */,\n" % (ids[k + "_group"], t) for k, t in targets)
    o.append("\t\t%s = {\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n%s\t\t\t\t%s /* Products */,\n\t\t\t);\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n"
             % (ids["main_group"], children, ids["products_group"]))
    prods = "".join("\t\t\t\t%s /* %s%s */,\n" % (ids[k + "_product"], t, product_types[k][2]) for k, t in targets)
    o.append("\t\t%s /* Products */ = {\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n%s\t\t\t);\n\t\t\tname = Products;\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n"
             % (ids["products_group"], prods))
    o.append("/* End PBXGroup section */\n\n")

    o.append("/* Begin PBXNativeTarget section */\n")
    for kind, tname in targets:
        deps = ""
        if kind != "app":
            deps = "\t\t\t\t%s /* PBXTargetDependency */,\n" % ids[kind + "_dep"]
        o.append(
            "\t\t%(t)s /* %(n)s */ = {\n\t\t\tisa = PBXNativeTarget;\n"
            "\t\t\tbuildConfigurationList = %(cl)s /* Build configuration list for PBXNativeTarget \"%(n)s\" */;\n"
            "\t\t\tbuildPhases = (\n\t\t\t\t%(s)s /* Sources */,\n\t\t\t\t%(f)s /* Frameworks */,\n\t\t\t\t%(r)s /* Resources */,\n\t\t\t);\n"
            "\t\t\tbuildRules = (\n\t\t\t);\n\t\t\tdependencies = (\n%(d)s\t\t\t);\n"
            "\t\t\tfileSystemSynchronizedGroups = (\n\t\t\t\t%(g)s /* %(n)s */,\n\t\t\t);\n"
            "\t\t\tname = %(qn)s;\n\t\t\tpackageProductDependencies = (\n\t\t\t);\n\t\t\tproductName = %(qn)s;\n"
            "\t\t\tproductReference = %(p)s /* %(n)s%(ext)s */;\n\t\t\tproductType = \"%(pt)s\";\n\t\t};\n"
            % {"t": ids[kind + "_target"], "n": tname, "qn": q(tname), "cl": ids[kind + "_cfglist"], "s": ids[kind + "_sources"],
               "f": ids[kind + "_frameworks"], "r": ids[kind + "_resources"], "d": deps, "g": ids[kind + "_group"],
               "p": ids[kind + "_product"], "ext": product_types[kind][2], "pt": product_types[kind][0]})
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
        % (ids["project"], attrs, ids["project_cfg_list"], name, ids["main_group"], ids["products_group"], target_list))
    o.append("/* End PBXProject section */\n\n")

    for section, key in (("PBXResourcesBuildPhase", "resources"), ("PBXSourcesBuildPhase", "sources")):
        label = "Resources" if key == "resources" else "Sources"
        o.append("/* Begin %s section */\n" % section)
        for kind, _ in targets:
            o.append("\t\t%s /* %s */ = {\n\t\t\tisa = %s;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t);\n"
                     "\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t};\n" % (ids[kind + "_" + key], label, section))
        o.append("/* End %s section */\n\n" % section)

    if unit or ui:
        o.append("/* Begin PBXTargetDependency section */\n")
        for kind, _ in targets[1:]:
            o.append("\t\t%s /* PBXTargetDependency */ = {\n\t\t\tisa = PBXTargetDependency;\n\t\t\ttarget = %s /* %s */;\n"
                     "\t\t\ttargetProxy = %s /* PBXContainerItemProxy */;\n\t\t};\n"
                     % (ids[kind + "_dep"], ids["app_target"], name, ids[kind + "_proxy"]))
        o.append("/* End PBXTargetDependency section */\n\n")

    o.append("/* Begin XCBuildConfiguration section */\n")
    for config, extra in (("Debug", PROJECT_DEBUG), ("Release", PROJECT_RELEASE)):
        s = dict(PROJECT_COMMON)
        s.update(extra)
        s["IPHONEOS_DEPLOYMENT_TARGET"] = ios
        o.append("\t\t%s /* %s */ = {\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {\n%s\t\t\t};\n\t\t\tname = %s;\n\t\t};\n"
                 % (ids["project_" + config.lower()], config, settings_block(s, 4), config))
    for kind, tname in targets:
        for config in ("Debug", "Release"):
            o.append("\t\t%s /* %s */ = {\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {\n%s\t\t\t};\n\t\t\tname = %s;\n\t\t};\n"
                     % (ids[kind + "_" + config], config, settings_block(target_settings(kind, tname, config), 4), config))
    o.append("/* End XCBuildConfiguration section */\n\n")

    o.append("/* Begin XCConfigurationList section */\n")
    lists = [("project_cfg_list", "project_debug", "project_release", 'PBXProject "%s"' % name)]
    lists += [(k + "_cfglist", k + "_Debug", k + "_Release", 'PBXNativeTarget "%s"' % t) for k, t in targets]
    for lst, dbg, rel, label in lists:
        o.append("\t\t%s /* Build configuration list for %s */ = {\n\t\t\tisa = XCConfigurationList;\n\t\t\tbuildConfigurations = (\n"
                 "\t\t\t\t%s /* Debug */,\n\t\t\t\t%s /* Release */,\n\t\t\t);\n\t\t\tdefaultConfigurationIsVisible = 0;\n"
                 "\t\t\tdefaultConfigurationName = Release;\n\t\t};\n" % (ids[lst], label, ids[dbg], ids[rel]))
    o.append("/* End XCConfigurationList section */\n")
    o.append("\t};\n\trootObject = %s /* Project object */;\n}\n" % ids["project"])
    return "".join(o), ids, targets


def build_scheme(name, ids, targets):
    def ref(kind, tname, ext):
        return ('<BuildableReference BuildableIdentifier = "primary" BlueprintIdentifier = "%s" '
                'BuildableName = "%s%s" BlueprintName = "%s" ReferencedContainer = "container:%s.xcodeproj"></BuildableReference>'
                % (ids[kind + "_target"], tname, ext, tname, name))
    testables = "".join(
        '\n         <TestableReference skipped = "NO" parallelizable = "YES">\n            %s\n         </TestableReference>'
        % ref(k, t, ".xctest") for k, t in targets[1:])
    app = ref("app", name, ".app")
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
      <Testables>%(testables)s
      </Testables>
   </TestAction>
   <LaunchAction buildConfiguration = "Debug" selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB" launchStyle = "0" useCustomWorkingDirectory = "NO" ignoresPersistentStateOnLaunch = "NO" debugDocumentVersioning = "YES" debugServiceExtension = "internal" allowLocationSimulation = "YES">
      <BuildableProductRunnable runnableDebuggingMode = "0">
         %(app)s
      </BuildableProductRunnable>
   </LaunchAction>
   <ProfileAction buildConfiguration = "Release" shouldUseLaunchSchemeArgsEnv = "YES" savedToolIdentifier = "" useCustomWorkingDirectory = "NO" debugDocumentVersioning = "YES">
      <BuildableProductRunnable runnableDebuggingMode = "0">
         %(app)s
      </BuildableProductRunnable>
   </ProfileAction>
   <AnalyzeAction buildConfiguration = "Debug"></AnalyzeAction>
   <ArchiveAction buildConfiguration = "Release" revealArchiveInOrganizer = "YES"></ArchiveAction>
</Scheme>
""" % {"app": app, "testables": testables}


def write(path, content, overwrite=True):
    if os.path.exists(path) and not overwrite:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(content)


UIKIT_APP_DELEGATE = """import UIKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        // Replaced during implementation (FontRegistrar.registerAll() goes here).
        return true
    }

    /// The scene manifest in Config/<Name>-Info.plist names SceneDelegate too; returning it here
    /// as well keeps the window working even if that fragment is removed.
    func application(_ application: UIApplication,
                     configurationForConnecting connectingSceneSession: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let configuration = UISceneConfiguration(name: "Default Configuration",
                                                 sessionRole: connectingSceneSession.role)
        configuration.delegateClass = SceneDelegate.self
        return configuration
    }
}
"""

UIKIT_SCENE_DELEGATE = """import UIKit

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        // Replaced during implementation with the architecture's root
        // (AppRouter / AppCoordinator / AppNavigator + Assembly).
        window.rootViewController = PlaceholderRootViewController()
        window.makeKeyAndVisible()
        self.window = window
    }
}

/// Temporary root; delete it when the architecture's root is wired in.
private final class PlaceholderRootViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        let label = UILabel()
        label.text = "__NAME__"
        label.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            label.centerYAnchor.constraint(equalTo: view.centerYAnchor),
        ])
    }
}
"""

UIKIT_INFO_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>UIApplicationSceneManifest</key>
	<dict>
		<key>UIApplicationSupportsMultipleScenes</key>
		<false/>
		<key>UISceneConfigurations</key>
		<dict>
			<key>UIWindowSceneSessionRoleApplication</key>
			<array>
				<dict>
					<key>UISceneConfigurationName</key>
					<string>Default Configuration</string>
					<key>UISceneDelegateClassName</key>
					<string>$(PRODUCT_MODULE_NAME).SceneDelegate</string>
				</dict>
			</array>
		</dict>
	</dict>
</dict>
</plist>
"""


def write_uikit_sources(root, app_dir, name):
    """UIKit entry: AppDelegate + SceneDelegate, and the Info.plist fragment outside the synced folder."""
    write(os.path.join(app_dir, "App", "AppDelegate.swift"), UIKIT_APP_DELEGATE, overwrite=False)
    write(os.path.join(app_dir, "App", "SceneDelegate.swift"), UIKIT_SCENE_DELEGATE.replace("__NAME__", name),
          overwrite=False)
    write(os.path.join(root, "Config", name + "-Info.plist"), UIKIT_INFO_PLIST, overwrite=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="App/target name, e.g. ShopApp (letters/digits only)")
    ap.add_argument("--bundle-id", required=True)
    ap.add_argument("--dir", required=True, help="Folder that will contain <Name>.xcodeproj")
    ap.add_argument("--ios", default="17.0", help="Deployment target (default 17.0)")
    ap.add_argument("--unit-tests", action="store_true")
    ap.add_argument("--ui-tests", action="store_true")
    ap.add_argument("--testing", choices=["xctest", "swift-testing"], default="xctest",
                    help="Framework for the placeholder unit test (UI tests always use XCUITest)")
    ap.add_argument("--force", action="store_true", help="Overwrite an existing project.pbxproj")
    ap.add_argument("--ui", choices=["swiftui", "uikit"], default="swiftui",
                    help="UI framework for the app entry (default swiftui). uikit generates AppDelegate + SceneDelegate")
    ap.add_argument("--info-key", action="append", default=[], metavar="KEY=VALUE",
                    help="Add INFOPLIST_KEY_<KEY> = VALUE to the app target (repeatable), "
                         "e.g. NSCameraUsageDescription=\"Scan receipts with the camera\"")
    args = ap.parse_args()

    if not re.match(r"^[A-Za-z][A-Za-z0-9]*$", args.name):
        sys.exit("--name must start with a letter and contain only letters and digits")
    info_keys = {}
    for item in args.info_key:
        key, sep, value = item.partition("=")
        key = key.strip()
        if key.startswith("INFOPLIST_KEY_"):
            key = key[len("INFOPLIST_KEY_"):]
        if not sep or not re.match(r"^[A-Za-z][A-Za-z0-9_]*$", key):
            sys.exit("--info-key expects KEY=VALUE with KEY like NSCameraUsageDescription, got: %r" % item)
        if "\n" in value or "\r" in value:
            sys.exit("--info-key value must be a single line: %r" % item)
        info_keys[key] = value
    root = os.path.abspath(args.dir)
    proj = os.path.join(root, args.name + ".xcodeproj")
    pbx_path = os.path.join(proj, "project.pbxproj")
    if os.path.exists(pbx_path) and not args.force:
        sys.exit("%s already exists (use --force to overwrite the project file; sources are never overwritten)" % pbx_path)

    pbx, ids, targets = build_pbxproj(args.name, args.bundle_id, args.ios, args.unit_tests, args.ui_tests,
                                      ui_framework=args.ui, info_keys=info_keys)
    write(pbx_path, pbx)
    write(os.path.join(proj, "project.xcworkspace", "contents.xcworkspacedata"),
          '<?xml version="1.0" encoding="UTF-8"?>\n<Workspace version = "1.0">\n   <FileRef location = "self:">\n   </FileRef>\n</Workspace>\n')
    write(os.path.join(proj, "xcshareddata", "xcschemes", args.name + ".xcscheme"), build_scheme(args.name, ids, targets))

    app_dir = os.path.join(root, args.name)
    if args.ui == "uikit":
        write_uikit_sources(root, app_dir, args.name)
    else:
        write(os.path.join(app_dir, "App", args.name + "App.swift"), """import SwiftUI

@main
struct %(n)sApp: App {
    var body: some Scene {
        WindowGroup {
            // Replaced during implementation with the architecture's root
            // (NavigationStack / Coordinator / Router).
            Text("%(n)s")
        }
    }
}
""" % {"n": args.name}, overwrite=False)
    xc = os.path.join(app_dir, "Resources", "Assets.xcassets")
    info = {"info": {"author": "xcode", "version": 1}}
    write(os.path.join(xc, "Contents.json"), json.dumps(info, indent=2) + "\n", overwrite=False)
    write(os.path.join(xc, "AccentColor.colorset", "Contents.json"),
          json.dumps({"colors": [{"idiom": "universal"}], "info": info["info"]}, indent=2) + "\n", overwrite=False)
    write(os.path.join(xc, "AppIcon.appiconset", "Contents.json"),
          json.dumps({"images": [{"idiom": "universal", "platform": "ios", "size": "1024x1024"}], "info": info["info"]}, indent=2) + "\n",
          overwrite=False)
    os.makedirs(os.path.join(app_dir, "Resources", "Fonts"), exist_ok=True)

    if args.unit_tests:
        if args.testing == "swift-testing":
            body = """import Testing
@testable import %(n)s

struct %(n)sTests {
    @Test func appModuleLoads() {
        #expect(Bool(true))
    }
}
"""
        else:
            body = """import XCTest
@testable import %(n)s

final class %(n)sTests: XCTestCase {
    func testAppModuleLoads() {
        XCTAssertTrue(true)
    }
}
"""
        write(os.path.join(root, args.name + "Tests", args.name + "Tests.swift"), body % {"n": args.name}, overwrite=False)
    if args.ui_tests:
        write(os.path.join(root, args.name + "UITests", args.name + "UITests.swift"), """import XCTest

final class %(n)sUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    func testAppLaunches() throws {
        let app = XCUIApplication()
        app.launchArguments += ["-ui-testing"]
        app.launch()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 10))
    }
}
""" % {"n": args.name}, overwrite=False)

    print("Created %s" % proj)
    print("Targets: %s" % ", ".join(t for _, t in targets))
    print("Sources folder (auto-synced, no pbxproj edits needed): %s" % app_dir)
    if args.ui == "uikit":
        print("UI: UIKit (AppDelegate + SceneDelegate); Info.plist fragment: %s"
              % os.path.join(root, "Config", args.name + "-Info.plist"))
    for key in sorted(info_keys):
        print("Info.plist key: INFOPLIST_KEY_%s" % key)
    print("Build:  xcodebuild -project %s -scheme %s -destination 'generic/platform=iOS Simulator' build"
          % (proj, args.name))


if __name__ == "__main__":
    main()
