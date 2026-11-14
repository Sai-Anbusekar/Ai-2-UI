#!/usr/bin/env python3
"""Copy extracted design assets into an Xcode asset catalog and font folder.

* SVG  -> <name>.imageset with "preserves-vector-representation" (single scale)
* PNG/JPG/WebP/GIF -> <name>.imageset. Files named foo@2x.png / foo@3x.png are
  grouped into one imageset; a lone file is treated as 1x unless --scale is given.
* Fonts (.ttf/.otf) -> <Resources>/Fonts/ (register them at runtime, see skill)
  .woff/.woff2 are reported: iOS cannot load them, convert or find TTF/OTF.

Asset names become lower_snake_case and must be unique; a name clash with an
existing imageset is skipped unless --overwrite is passed.

Usage:
  python3 import_assets.py --assets <HTML_Analysis/Assets> \
      --catalog <App>/Resources/Assets.xcassets --fonts <App>/Resources/Fonts \
      [--only name1,name2] [--scale 3] [--overwrite]

Prints a JSON map {source file -> asset name} to stdout (also written to
<assets>/xcassets_map.json) for the Asset_Mapping document.
"""
import argparse
import json
import os
import re
import shutil
import sys

RASTER = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
INFO = {"author": "xcode", "version": 1}


def asset_name(filename):
    base = os.path.splitext(os.path.basename(filename))[0]
    base = re.sub(r"@[23]x$", "", base)
    base = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_").lower()
    if not base or base[0].isdigit():
        base = "img_" + base
    return base


def scale_of(filename, default):
    m = re.search(r"@([23])x\.[A-Za-z]+$", filename)
    return "%sx" % m.group(1) if m else default


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assets", required=True, help="HTML_Analysis/Assets folder")
    ap.add_argument("--catalog", required=True, help="Path to Assets.xcassets")
    ap.add_argument("--fonts", help="Folder for .ttf/.otf files inside the app sources")
    ap.add_argument("--only", help="Comma-separated asset names (after renaming) to import")
    ap.add_argument("--scale", choices=["1", "2", "3"], default="1", help="Scale for raster files without @2x/@3x suffix")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(args.catalog):
        sys.exit("Asset catalog not found: %s" % args.catalog)
    only = set(n.strip() for n in args.only.split(",")) if args.only else None

    groups = {}
    for sub in ("svg", "images"):
        folder = os.path.join(args.assets, sub)
        if not os.path.isdir(folder):
            continue
        for fn in sorted(os.listdir(folder)):
            ext = os.path.splitext(fn)[1].lower()
            if ext != ".svg" and ext not in RASTER:
                continue
            groups.setdefault(asset_name(fn), []).append(os.path.join(folder, fn))

    mapping, skipped, warnings = {}, [], []
    for name, paths in sorted(groups.items()):
        if only and name not in only:
            continue
        target = os.path.join(args.catalog, name + ".imageset")
        if os.path.exists(target) and not args.overwrite:
            skipped.append(name)
            continue
        svgs = [p for p in paths if p.lower().endswith(".svg")]
        if svgs and len(paths) > 1:
            warnings.append("%s: both SVG and raster versions found; using the SVG" % name)
        os.makedirs(target, exist_ok=True)
        if svgs:
            src = svgs[0]
            shutil.copy2(src, os.path.join(target, name + ".svg"))
            contents = {"images": [{"filename": name + ".svg", "idiom": "universal"}], "info": INFO,
                        "properties": {"preserves-vector-representation": True}}
            text = open(src, encoding="utf-8", errors="ignore").read().lower()
            risky = [t for t in ("<style", "<text", "<filter", "<mask", "<foreignobject", "<image", "<pattern") if t in text]
            if risky:
                warnings.append("%s.svg uses %s; Xcode may render it incorrectly. Check it, or rasterise to @3x PNG." % (name, ", ".join(risky)))
            mapping[os.path.relpath(src, args.assets)] = name
        else:
            images = []
            used_scales = set()
            for src in paths:
                ext = os.path.splitext(src)[1].lower()
                if ext == ".webp":
                    warnings.append("%s: WebP needs iOS 14+ and is not optimised by asset catalogs; consider PNG." % os.path.basename(src))
                sc = scale_of(src, args.scale + "x")
                if sc in used_scales:
                    warnings.append("%s: duplicate %s file ignored" % (os.path.basename(src), sc))
                    continue
                used_scales.add(sc)
                dest_name = "%s%s%s" % (name, "" if sc == "1x" else "@" + sc, ext)
                shutil.copy2(src, os.path.join(target, dest_name))
                images.append({"filename": dest_name, "idiom": "universal", "scale": sc})
                mapping[os.path.relpath(src, args.assets)] = name
            for sc in ("1x", "2x", "3x"):
                if sc not in used_scales:
                    images.append({"idiom": "universal", "scale": sc})
            contents = {"images": images, "info": INFO}
        with open(os.path.join(target, "Contents.json"), "w") as fh:
            json.dump(contents, fh, indent=2)

    fonts_dir = os.path.join(args.assets, "fonts")
    if os.path.isdir(fonts_dir):
        for fn in sorted(os.listdir(fonts_dir)):
            ext = os.path.splitext(fn)[1].lower()
            if ext in (".ttf", ".otf"):
                if args.fonts:
                    os.makedirs(args.fonts, exist_ok=True)
                    shutil.copy2(os.path.join(fonts_dir, fn), os.path.join(args.fonts, fn))
                    mapping["fonts/" + fn] = "Fonts/" + fn
            elif ext in (".woff", ".woff2", ".eot"):
                warnings.append("fonts/%s: iOS cannot load %s. Get the TTF/OTF of the same family and weight." % (fn, ext))

    with open(os.path.join(args.assets, "xcassets_map.json"), "w") as fh:
        json.dump(mapping, fh, indent=2)
    print(json.dumps(mapping, indent=2))
    if skipped:
        print("Skipped (already in catalog): %s" % ", ".join(skipped), file=sys.stderr)
    for w in warnings:
        print("WARNING: " + w, file=sys.stderr)


if __name__ == "__main__":
    main()
