#!/usr/bin/env python3
"""Create the source-folder layout for the selected architecture.

Only folders are created (plus a STRUCTURE.md describing the rules), so it is
safe to run inside an existing project: nothing is overwritten.

Usage:
  python3 scaffold_architecture.py --arch mvvm|mvvm-c|viper|clean-mvvm \
      --sources <AppName source folder> --features "Login,Home,Profile" \
      [--dry-run]

Feature names should be UpperCamelCase screen groups from the screen inventory.
"""
import argparse
import os
import re
import sys

SHARED = [
    "App",
    "Core/Network",
    "Core/Network/Mock",
    "Core/Storage",
    "Core/Extensions",
    "Core/Utilities",
    "DesignSystem/Tokens",
    "DesignSystem/Components",
    "Resources/Fonts",
    "Resources/MockData",
]

LAYOUTS = {
    "mvvm": {
        "shared": ["Navigation"],
        "feature_root": "Features",
        "feature": ["Views", "ViewModels", "Models"],
        "rules": [
            "Views/ hold SwiftUI views only: layout, bindings, no business logic, no networking.",
            "ViewModels/ are @Observable (iOS 17+) or ObservableObject classes marked @MainActor; they own screen state and call services through protocols.",
            "Models/ hold feature-level value types (structs, enums).",
            "Navigation/ holds the app Route enum and the NavigationStack path owner (AppRouter).",
            "Core/Network exposes protocol-based services; Core/Network/Mock holds mock implementations backed by Resources/MockData JSON.",
        ],
    },
    "mvvm-c": {
        "shared": ["Coordinators"],
        "feature_root": "Features",
        "feature": ["Views", "ViewModels", "Models", "Coordinator"],
        "rules": [
            "Coordinators/ holds AppCoordinator (root), the Coordinator protocol and the shared Route definitions.",
            "Each feature's Coordinator/ builds that feature's views + view models and decides where to go next.",
            "ViewModels never import SwiftUI navigation APIs; they emit intents/closures (onLoginSucceeded) that the coordinator handles.",
            "Views never push or present other screens directly.",
        ],
    },
    "viper": {
        "shared": ["Navigation"],
        "feature_root": "Modules",
        "feature": ["View", "Interactor", "Presenter", "Entity", "Router", "Assembly"],
        "rules": [
            "View: SwiftUI view that renders a Presenter-owned view state and forwards user events to the Presenter.",
            "Presenter: @MainActor ObservableObject/@Observable; formats data for display, talks to Interactor and Router through protocols.",
            "Interactor: business logic and data fetching through service protocols; no UIKit/SwiftUI imports.",
            "Entity: plain data models.",
            "Router: navigation for the module (pushes routes onto the shared Navigation path or presents sheets).",
            "Assembly: the only place that wires View, Presenter, Interactor and Router together (dependency injection).",
        ],
    },
    "clean-mvvm": {
        "shared": [
            "Domain/Entities",
            "Domain/UseCases",
            "Domain/Repositories",
            "Data/Repositories",
            "Data/DataSources/Remote",
            "Data/DataSources/Mock",
            "Data/DTOs",
            "Data/Mappers",
            "DI",
            "Navigation",
        ],
        "feature_root": "Presentation",
        "feature": ["Views", "ViewModels"],
        "rules": [
            "Dependency rule: Presentation -> Domain <- Data. Domain imports nothing from Presentation or Data and never imports SwiftUI.",
            "Domain/Repositories holds repository protocols; Data/Repositories holds their implementations.",
            "Domain/UseCases holds one use case per user intent (LoginUseCase, FetchAccountsUseCase).",
            "Data/DTOs mirror API JSON exactly; Data/Mappers convert DTO <-> Entity. Views never see DTOs.",
            "Data/DataSources/Mock serves Resources/MockData JSON when no API is available.",
            "DI/ holds the composition root (AppContainer) that builds use cases, repositories and view models.",
        ],
    },
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arch", required=True, choices=sorted(LAYOUTS))
    ap.add_argument("--sources", required=True, help="App source folder, e.g. Application/ShopApp")
    ap.add_argument("--features", required=True, help="Comma-separated UpperCamelCase feature names")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    layout = LAYOUTS[args.arch]
    features = [f.strip() for f in args.features.split(",") if f.strip()]
    bad = [f for f in features if not re.match(r"^[A-Z][A-Za-z0-9]*$", f)]
    if bad:
        sys.exit("Feature names must be UpperCamelCase: %s" % ", ".join(bad))

    folders = SHARED + layout["shared"]
    for feat in features:
        for sub in layout["feature"]:
            folders.append("%s/%s/%s" % (layout["feature_root"], feat, sub))

    root = os.path.abspath(args.sources)
    created = []
    for rel in folders:
        path = os.path.join(root, rel)
        if not os.path.isdir(path):
            created.append(rel)
            if not args.dry_run:
                os.makedirs(path, exist_ok=True)

    doc = ["# Source structure: %s" % args.arch.upper(), "", "Generated by amber-ai-2-ui. Keep to these rules when adding code.", "", "## Rules", ""]
    doc += ["- " + r for r in layout["rules"]]
    doc += ["", "## Shared folders", ""] + ["- `%s/`" % f for f in SHARED + layout["shared"]]
    doc += ["", "## Features", ""] + ["- `%s/%s/` -> %s" % (layout["feature_root"], f, ", ".join(layout["feature"])) for f in features]
    # STRUCTURE.md lives next to (not inside) the synced source folder so it is not bundled into the app.
    doc_path = os.path.join(os.path.dirname(root), "STRUCTURE.md")
    if not args.dry_run:
        with open(doc_path, "w") as fh:
            fh.write("\n".join(doc) + "\n")

    print("%s %d folders under %s" % ("Would create" if args.dry_run else "Created", len(created), root))
    for rel in created:
        print("  " + rel)
    print("Rules written to %s" % doc_path)


if __name__ == "__main__":
    main()
