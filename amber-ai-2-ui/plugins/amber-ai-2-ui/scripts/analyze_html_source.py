#!/usr/bin/env python3
"""Static pre-pass over an HTML design (file, folder or .zip).

This does NOT replace visual inspection in a browser. It gives the visual
analyst a head start:
  * finds HTML entry points, CSS, JS, images, SVGs, fonts
  * copies every asset into <out>/Assets/{images,svg,fonts} (deduplicated)
  * exports every inline <svg> into its own .svg file (viewBox, paths, fills kept)
  * decodes data: URI images into files
  * collects CSS design-token candidates (custom properties, colours, fonts,
    sizes, radii, shadows, gradients, @font-face)
  * guesses candidate screens (ids/classes like screen/page/view, data-screen)
    and the JS navigation calls that switch between them

Outputs:
  <out>/source_inventory.json
  <out>/DesignSpecification/css_tokens.json
  <out>/Assets/...            (+ <out>/Assets/asset_index.json)

Usage:
  python3 -I analyze_html_source.py <html-file|folder|zip> --out <HTML_Analysis dir>

Stdlib only; Python 3.9+.
"""
import argparse
import base64
import collections
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".ico", ".heic", ".avif"}
SVG_EXT = {".svg"}
FONT_EXT = {".ttf", ".otf", ".woff", ".woff2", ".eot"}
CSS_EXT = {".css", ".scss"}
JS_EXT = {".js", ".mjs", ".jsx", ".ts", ".tsx"}
HTML_EXT = {".html", ".htm"}
SKIP_DIRS = {"node_modules", ".git", "__MACOSX", ".DS_Store"}

HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")
FUNC_COLOR_RE = re.compile(r"\b(?:rgba?|hsla?)\([^)]*\)")
VAR_DECL_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;}{]+)")
FONT_FAMILY_RE = re.compile(r"font-family\s*:\s*([^;}{]+)", re.I)
FONT_SIZE_RE = re.compile(r"font-size\s*:\s*([^;}{]+)", re.I)
FONT_WEIGHT_RE = re.compile(r"font-weight\s*:\s*([^;}{]+)", re.I)
LINE_HEIGHT_RE = re.compile(r"line-height\s*:\s*([^;}{]+)", re.I)
LETTER_SPACING_RE = re.compile(r"letter-spacing\s*:\s*([^;}{]+)", re.I)
RADIUS_RE = re.compile(r"border-radius\s*:\s*([^;}{]+)", re.I)
SHADOW_RE = re.compile(r"box-shadow\s*:\s*([^;}{]+)", re.I)
GRADIENT_RE = re.compile(r"(?:repeating-)?(?:linear|radial|conic)-gradient\((?:[^()]|\([^()]*\))*\)", re.I)
FONT_FACE_RE = re.compile(r"@font-face\s*{([^}]*)}", re.I)
URL_RE = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.I)
INLINE_SVG_RE = re.compile(r"<svg\b[^>]*>.*?</svg>", re.I | re.S)
DATA_URI_RE = re.compile(r"data:(image/[a-zA-Z0-9.+-]+|font/[a-zA-Z0-9.+-]+|application/font-[a-z0-9]+);base64,([A-Za-z0-9+/=\s]+)")
STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.I | re.S)
STYLE_ATTR_RE = re.compile(r"\sstyle\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)
SCRIPT_BLOCK_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.I | re.S)
SRC_HREF_RE = re.compile(r"\s(?:src|href|data-src|poster|xlink:href)\s*=\s*[\"']([^\"']+)[\"']", re.I)
SRCSET_RE = re.compile(r"\ssrcset\s*=\s*[\"']([^\"']+)[\"']", re.I)
SCREEN_ID_RE = re.compile(
    r"<(\w+)\b([^>]*?\b(?:id|class|data-screen|data-page|data-view)\s*=\s*[\"'][^\"']*"
    r"(?:screen|page|view|step|modal|sheet|dialog|popup|drawer|tab)[^\"']*[\"'][^>]*)>",
    re.I,
)
ATTR_RE = re.compile(r"([\w:-]+)\s*=\s*(\"[^\"]*\"|'[^']*')")
NAV_CALL_RE = re.compile(
    r"\b(show\w*|goTo\w*|go_to\w*|navigate\w*|open\w*|close\w*|switch\w*|toggle\w*|setScreen\w*|setPage\w*|router\.push|history\.pushState|location\.hash\s*=)"
    r"\s*\(?\s*['\"`]([^'\"`]{1,80})['\"`]",
)
ONCLICK_RE = re.compile(r"\son(?:click|submit|change|input|touchstart)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.I)
HREF_HASH_RE = re.compile(r"href\s*=\s*[\"']#([\w-]+)[\"']", re.I)


def sha1(data):
    return hashlib.sha1(data).hexdigest()


def read_text(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def safe_name(text, fallback="asset"):
    text = re.sub(r"[^A-Za-z0-9_-]+", "_", text or "").strip("_").lower()
    return (text or fallback)[:60]


def prepare_source(src, out_dir):
    """Return a folder holding the design. Zips are extracted safely."""
    src = os.path.abspath(src)
    if os.path.isdir(src):
        return src
    if zipfile.is_zipfile(src):
        dest = os.path.join(out_dir, "_source")
        if os.path.exists(dest):
            shutil.rmtree(dest)
        os.makedirs(dest)
        with zipfile.ZipFile(src) as zf:
            for member in zf.infolist():
                target = os.path.realpath(os.path.join(dest, member.filename))
                if not target.startswith(os.path.realpath(dest) + os.sep) and target != os.path.realpath(dest):
                    print("skipping unsafe zip entry: %s" % member.filename, file=sys.stderr)
                    continue
                if member.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(member) as s, open(target, "wb") as d:
                    shutil.copyfileobj(s, d)
        return dest
    if os.path.isfile(src):
        return os.path.dirname(src)
    raise SystemExit("Input not found: %s" % src)


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if name.startswith("."):
                continue
            yield os.path.join(dirpath, name)


class AssetStore(object):
    def __init__(self, assets_dir):
        self.dir = assets_dir
        self.by_hash = {}
        self.entries = []
        for sub in ("images", "svg", "fonts"):
            os.makedirs(os.path.join(assets_dir, sub), exist_ok=True)

    def _kind(self, ext):
        if ext in SVG_EXT:
            return "svg"
        if ext in FONT_EXT:
            return "fonts"
        return "images"

    def add(self, data, preferred_name, ext, origin, context=None):
        digest = sha1(data)
        if digest in self.by_hash:
            entry = self.by_hash[digest]
            if origin not in entry["origins"]:
                entry["origins"].append(origin)
            if context and context not in entry["contexts"]:
                entry["contexts"].append(context)
            return entry
        kind = self._kind(ext)
        base = safe_name(os.path.splitext(preferred_name)[0])
        name = base + ext
        n = 2
        while os.path.exists(os.path.join(self.dir, kind, name)):
            name = "%s_%d%s" % (base, n, ext)
            n += 1
        path = os.path.join(self.dir, kind, name)
        with open(path, "wb") as fh:
            fh.write(data)
        entry = {
            "file": os.path.relpath(path, os.path.dirname(self.dir)),
            "kind": kind,
            "bytes": len(data),
            "sha1": digest,
            "origins": [origin],
            "contexts": [context] if context else [],
        }
        if kind == "svg":
            entry.update(svg_meta(data))
        else:
            dims = image_size(data)
            if dims:
                entry["pixel_size"] = {"width": dims[0], "height": dims[1]}
        self.by_hash[digest] = entry
        self.entries.append(entry)
        return entry


def svg_meta(data):
    text = data.decode("utf-8", "ignore")
    head = re.search(r"<svg\b[^>]*>", text, re.I | re.S)
    meta = {}
    if head:
        attrs = dict((k.lower(), v[1:-1]) for k, v in ATTR_RE.findall(head.group(0)))
        for key in ("viewbox", "width", "height", "fill", "stroke"):
            if key in attrs:
                meta["viewBox" if key == "viewbox" else key] = attrs[key]
    risky = [tag for tag in ("<style", "<text", "<filter", "<mask", "<foreignObject", "<image", "<pattern", "currentColor")
             if tag.lower() in text.lower()]
    if risky:
        meta["xcode_vector_risks"] = risky
    return meta


def image_size(data):
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        if data[:3] == b"GIF":
            return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
        if data[:2] == b"\xff\xd8":
            i = 2
            while i < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
                i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
            if chunk == b"VP8 ":
                return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
    except Exception:
        return None
    return None


def svg_context(markup, html_text, start):
    """Best-effort label for an inline svg: its id/class/aria-label or the nearest attribute before it."""
    head = re.search(r"<svg\b[^>]*>", markup, re.I | re.S).group(0)
    attrs = dict((k.lower(), v[1:-1]) for k, v in ATTR_RE.findall(head))
    for key in ("id", "aria-label", "data-icon", "class"):
        if attrs.get(key):
            return attrs[key]
    before = html_text[max(0, start - 400):start]
    m = list(re.finditer(r"(?:id|class|aria-label|title)\s*=\s*[\"']([^\"']+)[\"']", before))
    if m:
        return m[-1].group(1)
    return None


def normalise_svg(markup):
    if "xmlns=" not in markup.split(">", 1)[0]:
        markup = markup.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    if "xlink:" in markup and "xmlns:xlink" not in markup.split(">", 1)[0]:
        markup = markup.replace("<svg", '<svg xmlns:xlink="http://www.w3.org/1999/xlink"', 1)
    return markup


def resolve_ref(ref, base_dir, root):
    ref = ref.split("#")[0].split("?")[0].strip()
    if not ref or re.match(r"^(https?:|data:|mailto:|tel:|javascript:|//)", ref, re.I):
        return None
    path = os.path.normpath(os.path.join(root if ref.startswith("/") else base_dir, ref.lstrip("/")))
    return path if os.path.isfile(path) else None


def counter_top(counter, n=40):
    return [{"value": k, "count": v} for k, v in counter.most_common(n)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="HTML file, folder or .zip")
    ap.add_argument("--out", required=True, help="HTML_Analysis output folder")
    args = ap.parse_args()

    out_dir = os.path.realpath(os.path.abspath(args.out))
    os.makedirs(os.path.join(out_dir, "DesignSpecification"), exist_ok=True)
    root = prepare_source(args.source, out_dir)
    store = AssetStore(os.path.join(out_dir, "Assets"))

    files = collections.defaultdict(list)
    for path in walk(root):
        real = os.path.realpath(path)
        if real.startswith(out_dir + os.sep) and not real.startswith(os.path.join(out_dir, "_source") + os.sep):
            continue
        ext = os.path.splitext(path)[1].lower()
        rel = os.path.relpath(path, root)
        if ext in HTML_EXT:
            files["html"].append(rel)
        elif ext in CSS_EXT:
            files["css"].append(rel)
        elif ext in JS_EXT:
            files["js"].append(rel)
        elif ext in IMAGE_EXT:
            files["images"].append(rel)
        elif ext in SVG_EXT:
            files["svg"].append(rel)
        elif ext in FONT_EXT:
            files["fonts"].append(rel)

    if os.path.isfile(args.source) and not zipfile.is_zipfile(args.source):
        entry_points = [os.path.relpath(os.path.abspath(args.source), root)]
    else:
        entry_points = sorted(files["html"], key=lambda p: (os.path.basename(p).lower() != "index.html", p.count(os.sep), p))

    # Copy asset files that exist on disk.
    for kind in ("images", "svg", "fonts"):
        for rel in files[kind]:
            with open(os.path.join(root, rel), "rb") as fh:
                store.add(fh.read(), os.path.basename(rel), os.path.splitext(rel)[1].lower(), rel)

    css_chunks = []  # (origin, text)
    js_chunks = []
    html_reports = []
    referenced = set()
    missing_refs = []

    for rel in files["css"]:
        css_chunks.append((rel, read_text(os.path.join(root, rel))))
    for rel in files["js"]:
        js_chunks.append((rel, read_text(os.path.join(root, rel))))

    for rel in files["html"]:
        path = os.path.join(root, rel)
        text = read_text(path)
        base_dir = os.path.dirname(path)
        for block in STYLE_BLOCK_RE.findall(text):
            css_chunks.append((rel + " <style>", block))
        inline_styles = [m[1:-1] for m in STYLE_ATTR_RE.findall(text)]
        if inline_styles:
            css_chunks.append((rel + " style=\"\"", ";\n".join(inline_styles)))
        for block in SCRIPT_BLOCK_RE.findall(text):
            if block.strip():
                js_chunks.append((rel + " <script>", block))

        refs = SRC_HREF_RE.findall(text) + [p.strip().split(" ")[0] for s in SRCSET_RE.findall(text) for p in s.split(",")]
        for ref in refs:
            target = resolve_ref(ref, base_dir, root)
            if target:
                referenced.add(os.path.relpath(target, root))
            elif not re.match(r"^(https?:|data:|mailto:|tel:|javascript:|#|//)", ref.strip(), re.I) and ref.strip():
                missing_refs.append({"in": rel, "ref": ref})

        svgs = []
        for i, m in enumerate(INLINE_SVG_RE.finditer(text)):
            markup = normalise_svg(m.group(0))
            ctx = svg_context(m.group(0), text, m.start())
            name = "inline_%s" % (safe_name(ctx, "svg_%03d" % (i + 1)))
            entry = store.add(markup.encode("utf-8"), name, ".svg", "%s inline svg #%d" % (rel, i + 1), ctx)
            svgs.append(entry["file"])

        screens = []
        seen = set()
        for tag, attr_text in SCREEN_ID_RE.findall(text):
            attrs = dict((k.lower(), v[1:-1]) for k, v in ATTR_RE.findall(attr_text))
            key = (attrs.get("id"), attrs.get("class"), attrs.get("data-screen"))
            if key in seen:
                continue
            seen.add(key)
            screens.append({k: v for k, v in (("tag", tag.lower()), ("id", attrs.get("id")), ("class", attrs.get("class")),
                                              ("data-screen", attrs.get("data-screen") or attrs.get("data-page") or attrs.get("data-view")))
                            if v})

        html_reports.append({
            "file": rel,
            "title": (re.search(r"<title>(.*?)</title>", text, re.I | re.S) or [None, None])[1],
            "viewport_meta": (re.search(r"<meta[^>]+name=[\"']viewport[\"'][^>]*>", text, re.I) or [None])[0],
            "candidate_screens_and_overlays": screens,
            "inline_svg_count": len(svgs),
            "onclick_handlers": sorted(set(a or b for a, b in ONCLICK_RE.findall(text)))[:200],
            "hash_links": sorted(set(HREF_HASH_RE.findall(text))),
            "forms": len(re.findall(r"<form\b", text, re.I)),
            "inputs": len(re.findall(r"<(?:input|textarea|select)\b", text, re.I)),
            "buttons": len(re.findall(r"<button\b", text, re.I)) + len(re.findall(r"role=[\"']button[\"']", text, re.I)),
        })

    # Data URIs and url() refs in CSS/JS/HTML.
    all_text = css_chunks + js_chunks + [(r, read_text(os.path.join(root, r))) for r in files["html"]]
    for origin, text in all_text:
        for i, (mime, payload) in enumerate(DATA_URI_RE.findall(text)):
            try:
                data = base64.b64decode(re.sub(r"\s+", "", payload))
            except Exception:
                continue
            sub = mime.split("/", 1)[1].split("+")[0].replace("x-font-", "").replace("font-", "")
            ext = {"jpeg": ".jpg", "svg": ".svg", "woff2": ".woff2", "woff": ".woff", "ttf": ".ttf", "otf": ".otf",
                   "truetype": ".ttf", "opentype": ".otf"}.get(sub, "." + sub)
            store.add(data, "datauri_%s_%d" % (safe_name(os.path.basename(origin)), i + 1), ext, origin + " data: URI")
    for origin, text in css_chunks:
        base = os.path.dirname(os.path.join(root, origin.split(" ")[0]))
        for ref in URL_RE.findall(text):
            target = resolve_ref(ref, base, root)
            if target:
                referenced.add(os.path.relpath(target, root))

    # Design-token candidates.
    colors, families, sizes, weights, lhs, spacing, radii, shadows, gradients = (collections.Counter() for _ in range(9))
    variables = collections.OrderedDict()
    font_faces = []
    for origin, text in css_chunks:
        for name, value in VAR_DECL_RE.findall(text):
            variables.setdefault(name.strip(), {"value": value.strip(), "defined_in": origin})
        colors.update(c.lower() for c in HEX_RE.findall(text))
        colors.update(re.sub(r"\s+", "", c.lower()) for c in FUNC_COLOR_RE.findall(text))
        families.update(v.strip() for v in FONT_FAMILY_RE.findall(text))
        sizes.update(v.strip() for v in FONT_SIZE_RE.findall(text))
        weights.update(v.strip() for v in FONT_WEIGHT_RE.findall(text))
        lhs.update(v.strip() for v in LINE_HEIGHT_RE.findall(text))
        spacing.update(v.strip() for v in LETTER_SPACING_RE.findall(text))
        radii.update(v.strip() for v in RADIUS_RE.findall(text))
        shadows.update(v.strip() for v in SHADOW_RE.findall(text))
        gradients.update(re.sub(r"\s+", " ", g) for g in GRADIENT_RE.findall(text))
        for block in FONT_FACE_RE.findall(text):
            fam = re.search(r"font-family\s*:\s*([^;]+)", block, re.I)
            font_faces.append({
                "family": fam.group(1).strip().strip("'\"") if fam else None,
                "weight": (re.search(r"font-weight\s*:\s*([^;]+)", block, re.I) or [None, None])[1],
                "style": (re.search(r"font-style\s*:\s*([^;]+)", block, re.I) or [None, None])[1],
                "src": URL_RE.findall(block),
                "defined_in": origin,
            })

    google_fonts = sorted(set(re.findall(r"fonts\.googleapis\.com/css2?\?[^\"')\s]+", "\n".join(t for _, t in all_text))))

    nav_calls = collections.Counter()
    for origin, text in js_chunks + [(r["file"], " ".join(r["onclick_handlers"])) for r in html_reports]:
        for fn, target in NAV_CALL_RE.findall(text):
            nav_calls["%s('%s')" % (fn, target)] += 1

    tokens = {
        "note": "Candidates parsed from source. Confirm every value with computed styles in the rendered page before using it.",
        "css_custom_properties": variables,
        "colors_by_frequency": counter_top(colors, 80),
        "gradients": counter_top(gradients, 30),
        "font_families": counter_top(families),
        "font_faces": font_faces,
        "google_fonts_links": google_fonts,
        "font_sizes": counter_top(sizes),
        "font_weights": counter_top(weights),
        "line_heights": counter_top(lhs),
        "letter_spacing": counter_top(spacing),
        "border_radii": counter_top(radii),
        "box_shadows": counter_top(shadows),
    }
    with open(os.path.join(out_dir, "DesignSpecification", "css_tokens.json"), "w") as fh:
        json.dump(tokens, fh, indent=2)

    unused = sorted(set(files["images"] + files["svg"] + files["fonts"]) - referenced)
    inventory = {
        "source_root": root,
        "entry_points": entry_points,
        "files": {k: sorted(v) for k, v in files.items()},
        "html_pages": html_reports,
        "js_navigation_calls": counter_top(nav_calls, 200),
        "missing_local_references": missing_refs,
        "assets_on_disk_not_referenced_by_html_or_css": unused,
        "external_dependencies": sorted(set(
            m for _, t in all_text for m in re.findall(r"(?:src|href)\s*=\s*[\"'](https?://[^\"']+)[\"']", t))),
        "asset_count": len(store.entries),
    }
    with open(os.path.join(out_dir, "source_inventory.json"), "w") as fh:
        json.dump(inventory, fh, indent=2)
    with open(os.path.join(out_dir, "Assets", "asset_index.json"), "w") as fh:
        json.dump(store.entries, fh, indent=2)

    print("Source root:      %s" % root)
    print("Entry points:     %s" % ", ".join(entry_points[:5]) or "none")
    print("HTML/CSS/JS:      %d / %d / %d" % (len(files["html"]), len(files["css"]), len(files["js"])))
    print("Assets extracted: %d (svg %d, images %d, fonts %d)" % (
        len(store.entries), sum(e["kind"] == "svg" for e in store.entries),
        sum(e["kind"] == "images" for e in store.entries), sum(e["kind"] == "fonts" for e in store.entries)))
    print("Candidate screens/overlays: %d" % sum(len(r["candidate_screens_and_overlays"]) for r in html_reports))
    print("CSS variables: %d, distinct colours: %d" % (len(variables), len(colors)))
    if missing_refs:
        print("WARNING: %d local references point to missing files (see source_inventory.json)" % len(missing_refs))
    if google_fonts or inventory["external_dependencies"]:
        print("NOTE: external dependencies found (fonts/CDN). Font files may need downloading with user approval.")
    print("Wrote %s" % out_dir)


if __name__ == "__main__":
    main()
