#!/usr/bin/env python3
"""Convert simple SVG files to Android VectorDrawable XML (res/drawable/<name>.xml).

Supported: <svg> (viewBox, width, height), <g>, <a>, <path>, <circle>, <ellipse>, <rect> (rx/ry),
<line>, <polyline>, <polygon>; presentation attributes and inline style="" for fill, stroke,
stroke-width, stroke-linecap, stroke-linejoin, stroke-miterlimit, opacity, fill-opacity,
stroke-opacity, fill-rule, display/visibility; transform translate/scale/rotate/matrix (without
skew) as <group>; clip-path="url(#id)" whose clipPath holds simple shapes (userSpaceOnUse).
Colours: #rgb, #rgba, #rrggbb, #rrggbbaa (CSS order, converted to Android #AARRGGBB), rgb()/rgba(),
common names, currentColor (--current-color, default black).

Not supported (file is skipped and reported, use a PNG fallback or --force): <text>, <mask>,
<filter>, gradients (fill/stroke="url(#gradient)"), <image>, <pattern>, <use>/<symbol>, <style>,
<foreignObject>, <marker>, nested <svg>, skew transforms, percentage lengths.
--force writes a best-effort drawable anyway (gradients become their average colour, unsupported
elements are dropped) and lists what was approximated. Always look at forced output.

Usage:
  python3 svg_to_vector.py <file.svg | folder> [...] --out app/src/main/res/drawable \
      [--force] [--overwrite] [--current-color "#000000"] [--report report.json]

Output names: lowercase [a-z0-9_] (ic-eye.svg -> ic_eye.xml), prefixed "img_" when starting with a
digit. Never write non-XML files into res/drawable; the report goes to stdout or --report.
PNG fallback for skipped files: export @3x PNG to res/drawable-xxhdpi/<name>.png (e.g. from the
browser at devicePixelRatio 3, or `rsvg-convert -z 3` if installed).

Stdlib only; Python 3.9+.
"""
import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

NAMED_COLORS = {
    "black": "000000", "white": "ffffff", "red": "ff0000", "green": "008000", "blue": "0000ff",
    "yellow": "ffff00", "orange": "ffa500", "gray": "808080", "grey": "808080", "silver": "c0c0c0",
    "purple": "800080", "navy": "000080", "teal": "008080", "maroon": "800000", "lime": "00ff00",
    "aqua": "00ffff", "cyan": "00ffff", "fuchsia": "ff00ff", "magenta": "ff00ff", "olive": "808000",
    "darkgray": "a9a9a9", "darkgrey": "a9a9a9", "lightgray": "d3d3d3", "lightgrey": "d3d3d3",
    "pink": "ffc0cb", "brown": "a52a2a", "gold": "ffd700", "indigo": "4b0082", "violet": "ee82ee",
}
INHERITED = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit",
             "fill-opacity", "stroke-opacity", "fill-rule", "visibility", "clip-rule")
UNSUPPORTED_TAGS = {"text", "tspan", "mask", "filter", "image", "pattern", "use", "symbol", "style",
                    "foreignObject", "marker", "switch", "svg", "textPath"}
IGNORED_TAGS = {"title", "desc", "metadata", "defs", "clipPath", "linearGradient", "radialGradient", "stop"}
SHAPES = {"path", "circle", "ellipse", "rect", "line", "polyline", "polygon"}
ARG_COUNT = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


class Unsupported(Exception):
    pass


def local(tag):
    return tag.split("}", 1)[1] if "}" in tag else tag


def fmt(value):
    text = ("%.4f" % value).rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def length(value, default=0.0):
    if value is None:
        return default
    value = value.strip()
    if value.endswith("%"):
        raise Unsupported("percentage length %r" % value)
    m = NUM_RE.match(value)
    if not m:
        return default
    return float(m.group(0))


# ---------------------------------------------------------------- path data

class PathScanner:
    def __init__(self, d):
        self.d = d
        self.i = 0

    def skip(self):
        while self.i < len(self.d) and self.d[self.i] in " \t\r\n,":
            self.i += 1

    def at_number(self):
        self.skip()
        return self.i < len(self.d) and (self.d[self.i].isdigit() or self.d[self.i] in "+-.")

    def number(self):
        self.skip()
        m = NUM_RE.match(self.d, self.i)
        if not m:
            raise Unsupported("bad path data near %r" % self.d[self.i:self.i + 12])
        self.i = m.end()
        return float(m.group(0))

    def flag(self):
        self.skip()
        if self.i < len(self.d) and self.d[self.i] in "01":
            self.i += 1
            return float(self.d[self.i - 1])
        raise Unsupported("bad arc flag near %r" % self.d[self.i:self.i + 12])


def normalize_path(d):
    """Re-emit SVG path data with explicit separators and explicit command letters.

    Android's path parser mishandles compressed arc flags ("a1 1 0 011 1") and some implicit
    repeats, so every segment gets its own letter and single-space separators.
    """
    s = PathScanner(d)
    out = []
    cmd = None
    while True:
        s.skip()
        if s.i >= len(d):
            break
        ch = d[s.i]
        if ch.isalpha():
            if ch.upper() not in ARG_COUNT:
                raise Unsupported("unknown path command %r" % ch)
            cmd = ch
            s.i += 1
            if cmd.upper() == "Z":
                out.append(cmd)
                continue
        elif cmd is None or cmd.upper() == "Z":
            raise Unsupported("path data without command near %r" % d[s.i:s.i + 12])
        # one argument group
        n = ARG_COUNT[cmd.upper()]
        args = []
        for k in range(n):
            if cmd.upper() == "A" and k in (3, 4):
                args.append(s.flag())
            else:
                args.append(s.number())
        out.append(cmd + " ".join(fmt(a) for a in args))
        # implicit repeats: M/m continue as L/l
        while s.at_number():
            rep = {"M": "L", "m": "l"}.get(cmd, cmd)
            args = []
            for k in range(n):
                if rep.upper() == "A" and k in (3, 4):
                    args.append(s.flag())
                else:
                    args.append(s.number())
            out.append(rep + " ".join(fmt(a) for a in args))
            cmd = rep
    if not out:
        return ""
    if out[0][0] not in "Mm":
        raise Unsupported("path data must start with M")
    return " ".join(out)


def ellipse_path(cx, cy, rx, ry):
    if rx <= 0 or ry <= 0:
        return ""
    return "M%s %s A%s %s 0 1 0 %s %s A%s %s 0 1 0 %s %s Z" % (
        fmt(cx - rx), fmt(cy), fmt(rx), fmt(ry), fmt(cx + rx), fmt(cy),
        fmt(rx), fmt(ry), fmt(cx - rx), fmt(cy))


def rect_path(x, y, w, h, rx, ry):
    if w <= 0 or h <= 0:
        return ""
    if rx is None and ry is None:
        rx = ry = 0.0
    elif rx is None:
        rx = ry
    elif ry is None:
        ry = rx
    rx, ry = min(max(rx, 0), w / 2), min(max(ry, 0), h / 2)
    if rx == 0 or ry == 0:
        return "M%s %s H%s V%s H%s Z" % (fmt(x), fmt(y), fmt(x + w), fmt(y + h), fmt(x))
    f = fmt
    return ("M%s %s H%s A%s %s 0 0 1 %s %s V%s A%s %s 0 0 1 %s %s H%s A%s %s 0 0 1 %s %s V%s "
            "A%s %s 0 0 1 %s %s Z") % (
        f(x + rx), f(y), f(x + w - rx), f(rx), f(ry), f(x + w), f(y + ry), f(y + h - ry),
        f(rx), f(ry), f(x + w - rx), f(y + h), f(x + rx), f(rx), f(ry), f(x), f(y + h - ry),
        f(y + ry), f(rx), f(ry), f(x + rx), f(y))


def points_path(points, close):
    nums = [float(n) for n in NUM_RE.findall(points or "")]
    if len(nums) < 4:
        return ""
    pairs = list(zip(nums[0::2], nums[1::2]))
    d = "M%s %s" % (fmt(pairs[0][0]), fmt(pairs[0][1]))
    d += "".join(" L%s %s" % (fmt(px), fmt(py)) for px, py in pairs[1:])
    return d + (" Z" if close else "")


def shape_path(el):
    tag = local(el.tag)
    a = el.attrib
    if tag == "path":
        return normalize_path(a.get("d", ""))
    if tag == "circle":
        r = length(a.get("r"))
        return ellipse_path(length(a.get("cx")), length(a.get("cy")), r, r)
    if tag == "ellipse":
        return ellipse_path(length(a.get("cx")), length(a.get("cy")), length(a.get("rx")), length(a.get("ry")))
    if tag == "rect":
        rx = length(a["rx"]) if "rx" in a else None
        ry = length(a["ry"]) if "ry" in a else None
        return rect_path(length(a.get("x")), length(a.get("y")), length(a.get("width")), length(a.get("height")), rx, ry)
    if tag == "line":
        return "M%s %s L%s %s" % (fmt(length(a.get("x1"))), fmt(length(a.get("y1"))),
                                  fmt(length(a.get("x2"))), fmt(length(a.get("y2"))))
    if tag in ("polyline", "polygon"):
        return points_path(a.get("points"), tag == "polygon")
    return ""


# ---------------------------------------------------------------- transforms

def parse_transform(text):
    """Return the affine matrix (a, b, c, d, e, f) of an SVG transform list."""
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(x) for x in NUM_RE.findall(args)]
        if name == "translate":
            t = (1, 0, 0, 1, v[0] if v else 0, v[1] if len(v) > 1 else 0)
        elif name == "scale":
            sx = v[0] if v else 1
            t = (sx, 0, 0, v[1] if len(v) > 1 else sx, 0, 0)
        elif name == "rotate":
            ang = math.radians(v[0] if v else 0)
            cos, sin = math.cos(ang), math.sin(ang)
            t = (cos, sin, -sin, cos, 0, 0)
            if len(v) >= 3:
                cx, cy = v[1], v[2]
                t = multiply(multiply((1, 0, 0, 1, cx, cy), t), (1, 0, 0, 1, -cx, -cy))
        elif name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name in ("skewX", "skewY"):
            raise Unsupported("skew transform")
        else:
            raise Unsupported("transform %s(%s)" % (name, args))
        m = multiply(m, t)
    return m


def multiply(m1, m2):
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def group_attrs(matrix):
    """Decompose into VectorDrawable group attributes (translate * rotate * scale, pivot 0)."""
    a, b, c, d, e, f = matrix
    if (a, b, c, d, e, f) == (1, 0, 0, 1, 0, 0):
        return None
    sx = math.hypot(a, b)
    if sx == 0:
        raise Unsupported("degenerate transform")
    rot = math.atan2(b, a)
    sy = (a * d - b * c) / sx
    if abs(c - (-math.sin(rot) * sy)) > 1e-4 or abs(d - math.cos(rot) * sy) > 1e-4:
        raise Unsupported("skewed matrix transform")
    attrs = []
    if abs(e) > 1e-9:
        attrs.append(("android:translateX", fmt(e)))
    if abs(f) > 1e-9:
        attrs.append(("android:translateY", fmt(f)))
    if abs(rot) > 1e-9:
        attrs.append(("android:rotation", fmt(math.degrees(rot))))
    if abs(sx - 1) > 1e-9:
        attrs.append(("android:scaleX", fmt(sx)))
    if abs(sy - 1) > 1e-9:
        attrs.append(("android:scaleY", fmt(sy)))
    return attrs


# ---------------------------------------------------------------- colours and style

def parse_style(el):
    attrs = {k: v for k, v in el.attrib.items() if "}" not in k}
    for decl in (el.attrib.get("style") or "").split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            attrs[k.strip()] = v.strip()
    return attrs


class Converter:
    def __init__(self, current_color, force):
        self.current_color = current_color
        self.force = force
        self.problems = []      # unsupported features found
        self.notes = []         # approximations / informational
        self.colors = set()
        self.ids = {}

    def problem(self, text):
        if text not in self.problems:
            self.problems.append(text)

    def color(self, value, what):
        """Return (android colour '#AARRGGBB' or None for none, alpha multiplier)."""
        if value is None:
            return None
        v = value.strip()
        low = v.lower()
        if low in ("none", "transparent"):
            return None
        if low == "currentcolor":
            v = self.current_color
            low = v.lower()
            self.notes.append("currentColor -> %s (tint it in Compose)" % v)
        if low.startswith("url("):
            ref = re.match(r"url\(\s*#([^)\s]+)\s*\)", v)
            target = self.ids.get(ref.group(1)) if ref else None
            tag = local(target.tag) if target is not None else None
            if tag in ("linearGradient", "radialGradient"):
                self.problem("gradient %s (%s)" % (what, ref.group(1)))
                return self.gradient_average(target)
            self.problem("%s references missing paint %s" % (what, v))
            return None
        if low in NAMED_COLORS:
            return "#FF" + NAMED_COLORS[low].upper()
        m = re.match(r"^#([0-9a-fA-F]{3,8})$", v)
        if m:
            h = m.group(1)
            if len(h) in (3, 4):
                h = "".join(ch * 2 for ch in h)
            if len(h) == 6:
                return "#FF" + h.upper()
            if len(h) == 8:
                return "#" + h[6:8].upper() + h[:6].upper()
        m = re.match(r"^rgba?\(([^)]*)\)$", low)
        if m:
            parts = [p.strip() for p in re.split(r"[,\s/]+", m.group(1)) if p.strip()]
            if len(parts) >= 3:
                rgb = []
                for p in parts[:3]:
                    rgb.append(round(float(p[:-1]) * 2.55) if p.endswith("%") else round(float(p)))
                alpha = 1.0
                if len(parts) > 3:
                    alpha = float(parts[3][:-1]) / 100 if parts[3].endswith("%") else float(parts[3])
                return "#%02X%02X%02X%02X" % (round(alpha * 255), *[max(0, min(255, c)) for c in rgb])
        self.problem("unknown colour %r" % value)
        return None

    def gradient_average(self, gradient):
        cols = []
        for stop in gradient.iter():
            if local(stop.tag) != "stop":
                continue
            st = parse_style(stop)
            c = self.color(st.get("stop-color", "#000000"), "stop")
            if c:
                cols.append(c)
        if not cols and gradient.get("{http://www.w3.org/1999/xlink}href", gradient.get("href")):
            return None
        if not cols:
            return None
        avg = [round(sum(int(c[i:i + 2], 16) for c in cols) / len(cols)) for i in (1, 3, 5, 7)]
        self.notes.append("gradient flattened to average colour")
        return "#%02X%02X%02X%02X" % tuple(avg)

    # ------------------------------------------------------------ tree walk

    def convert(self, path):
        tree = ET.parse(path)
        root = tree.getroot()
        if local(root.tag) != "svg":
            raise Unsupported("root element is not <svg>")
        for el in root.iter():
            if "id" in el.attrib:
                self.ids[el.attrib["id"]] = el
            tag = local(el.tag)
            if tag in UNSUPPORTED_TAGS and el is not root:
                self.problem("<%s>" % tag)
        vb = [float(n) for n in NUM_RE.findall(root.get("viewBox", ""))]
        width = root.get("width")
        height = root.get("height")
        if len(vb) == 4:
            minx, miny, vw, vh = vb
        else:
            minx = miny = 0.0
            vw, vh = length(width, 24), length(height, 24)
        try:
            w = length(width, vw) if width else vw
            h = length(height, vh) if height else vh
        except Unsupported:
            w, h = vw, vh
        if vw <= 0 or vh <= 0:
            raise Unsupported("empty viewBox")
        body = []
        root_style = {k: v for k, v in parse_style(root).items() if k in INHERITED or k == "opacity"}
        style = {"fill": "#000000"}
        style.update({k: v for k, v in root_style.items() if k in INHERITED})
        opacity = float(root_style.get("opacity", 1))
        children = self.walk(root, style, opacity, 2 if (minx or miny) else 1)
        if minx or miny:
            body.append('    <group android:translateX="%s" android:translateY="%s">' % (fmt(-minx), fmt(-miny)))
            body.extend(children)
            body.append("    </group>")
        else:
            body.extend(children)
        if not children:
            raise Unsupported("no drawable shapes")
        header = ('<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
                  '    android:width="%sdp"\n    android:height="%sdp"\n'
                  '    android:viewportWidth="%s"\n    android:viewportHeight="%s">'
                  % (fmt(w), fmt(h), fmt(vw), fmt(vh)))
        xml = ('<?xml version="1.0" encoding="utf-8"?>\n<!-- Generated by svg_to_vector.py from %s -->\n%s\n%s\n</vector>\n'
               % (os.path.basename(path).replace("--", "-"), header, "\n".join(body)))
        return xml

    def walk(self, parent, style, opacity, depth):
        out = []
        for el in parent:
            tag = local(el.tag)
            if tag in IGNORED_TAGS or tag in UNSUPPORTED_TAGS:
                continue
            if tag not in SHAPES and tag not in ("g", "a"):
                self.problem("<%s>" % tag)
                continue
            attrs = parse_style(el)
            if attrs.get("display") == "none" or attrs.get("visibility") in ("hidden", "collapse"):
                continue
            child_style = dict(style)
            child_style.update({k: v for k, v in attrs.items() if k in INHERITED})
            child_opacity = opacity * float(attrs.get("opacity", 1))
            if child_opacity <= 0:
                self.notes.append("skipped invisible <%s> (opacity 0)" % tag)
                continue
            if tag in ("g", "a") and attrs.get("opacity") not in (None, "1"):
                self.notes.append("group opacity applied to each child (differs where children overlap)")
            for bad in ("mask", "filter"):
                if attrs.get(bad):
                    self.problem("%s attribute" % bad)
            pad = "    " * depth
            wrappers = []
            transform = attrs.get("transform")
            if transform:
                try:
                    g = group_attrs(parse_transform(transform))
                except Unsupported as err:
                    self.problem(str(err))
                    g = None
                if g:
                    wrappers.append(g)
            clip = self.clip_path(attrs.get("clip-path"))
            inner_depth = depth + (1 if (wrappers or clip) else 0)
            if tag in ("g", "a"):
                inner = self.walk(el, child_style, child_opacity, inner_depth)
            else:
                inner = self.shape(el, child_style, child_opacity, inner_depth)
            if not inner:
                continue
            if wrappers or clip:
                ga = " ".join('%s="%s"' % kv for kv in (wrappers[0] if wrappers else []))
                out.append("%s<group%s>" % (pad, (" " + ga) if ga else ""))
                if clip:
                    out.append('%s    <clip-path android:pathData=%s />' % (pad, quoteattr(clip)))
                out.extend(inner)
                out.append("%s</group>" % pad)
            else:
                out.extend(inner)
        return out

    def clip_path(self, value):
        if not value or value == "none":
            return None
        m = re.match(r"url\(\s*#([^)\s]+)\s*\)", value)
        target = self.ids.get(m.group(1)) if m else None
        if target is None or local(target.tag) != "clipPath":
            self.problem("clip-path %s not found" % value)
            return None
        if target.get("clipPathUnits") == "objectBoundingBox":
            self.problem("clip-path with objectBoundingBox units")
            return None
        parts = []
        for child in target:
            if local(child.tag) not in SHAPES or child.get("transform"):
                self.problem("complex clip-path %s" % value)
                return None
            d = shape_path(child)
            if d:
                parts.append(d)
        return " ".join(parts) or None

    def shape(self, el, style, opacity, depth):
        tag = local(el.tag)
        d = shape_path(el)
        if not d:
            return []
        pad = "    " * depth
        attrs = [("android:pathData", d)]
        fill = None if tag == "line" else self.color(style.get("fill"), "fill")   # a line has no area
        if fill:
            alpha = opacity * float(style.get("fill-opacity", 1))
            attrs.append(("android:fillColor", fill))
            self.colors.add(fill[3:] if fill[1:3] == "FF" else fill)
            if alpha < 1:
                attrs.append(("android:fillAlpha", fmt(alpha)))
            if style.get("fill-rule") == "evenodd":
                attrs.append(("android:fillType", "evenOdd"))
        stroke = self.color(style.get("stroke"), "stroke")
        stroke_width = length(style.get("stroke-width"), 1.0)
        if stroke and stroke_width > 0:
            alpha = opacity * float(style.get("stroke-opacity", 1))
            attrs.append(("android:strokeColor", stroke))
            self.colors.add(stroke[3:] if stroke[1:3] == "FF" else stroke)
            attrs.append(("android:strokeWidth", fmt(stroke_width)))
            if alpha < 1:
                attrs.append(("android:strokeAlpha", fmt(alpha)))
            cap = style.get("stroke-linecap")
            if cap in ("round", "square", "butt"):
                attrs.append(("android:strokeLineCap", cap))
            join = style.get("stroke-linejoin")
            if join in ("round", "bevel", "miter"):
                attrs.append(("android:strokeLineJoin", join))
            elif join in ("miter-clip", "arcs"):
                attrs.append(("android:strokeLineJoin", "miter"))
            if style.get("stroke-miterlimit"):
                attrs.append(("android:strokeMiterLimit", fmt(length(style.get("stroke-miterlimit"), 4))))
        if len(attrs) == 1:
            return []     # neither fill nor stroke: invisible
        lines = ["%s<path" % pad]
        lines += ["%s    %s=%s" % (pad, k, quoteattr(v)) for k, v in attrs]
        lines[-1] += " />"
        return lines


def resource_name(path):
    base = os.path.splitext(os.path.basename(path))[0]
    name = re.sub(r"[^a-z0-9_]+", "_", base.lower()).strip("_")
    if not name or not name[0].isalpha():
        name = "img_" + name
    return name


def collect(inputs):
    files = []
    for item in inputs:
        if os.path.isdir(item):
            files += [os.path.join(item, f) for f in sorted(os.listdir(item)) if f.lower().endswith(".svg")]
        elif item.lower().endswith(".svg"):
            files.append(item)
        else:
            print("skipping %s (not an .svg)" % item, file=sys.stderr)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="SVG files and/or folders")
    ap.add_argument("--out", required=True, help="res/drawable folder")
    ap.add_argument("--force", action="store_true", help="Write best-effort output for files with unsupported features")
    ap.add_argument("--overwrite", action="store_true", help="Replace existing drawables")
    ap.add_argument("--current-color", default="#000000")
    ap.add_argument("--report", help="Also write the JSON report here (never inside res/)")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    report, seen = {}, {}
    counts = {"converted": 0, "forced": 0, "skipped": 0, "exists": 0, "failed": 0}
    for src in collect(args.inputs):
        name = resource_name(src)
        entry = {"output": None, "status": None, "problems": [], "notes": []}
        report[src] = entry
        if name in seen:
            entry["status"] = "failed"
            entry["problems"] = ["name %s already used by %s" % (name, seen[name])]
            counts["failed"] += 1
            continue
        seen[name] = src
        dest = os.path.join(args.out, name + ".xml")
        if os.path.exists(dest) and not args.overwrite:
            entry["status"] = "exists"
            entry["output"] = dest
            counts["exists"] += 1
            continue
        conv = Converter(args.current_color, args.force)
        try:
            xml = conv.convert(src)
        except (Unsupported, ET.ParseError, ValueError) as err:
            entry["status"] = "failed"
            entry["problems"] = conv.problems + [str(err)]
            counts["failed"] += 1
            continue
        entry["problems"] = conv.problems
        entry["notes"] = sorted(set(conv.notes))
        entry["tintable"] = len(conv.colors) == 1
        if conv.problems and not args.force:
            entry["status"] = "skipped"
            entry["suggestion"] = "PNG fallback: export @3x to res/drawable-xxhdpi/%s.png (or rerun with --force and check)" % name
            counts["skipped"] += 1
            continue
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(xml)
        entry["output"] = dest
        entry["status"] = "forced" if conv.problems else "converted"
        counts[entry["status"]] += 1

    for src, e in report.items():
        flag = {"converted": "OK  ", "forced": "WARN", "skipped": "SKIP", "exists": "KEEP", "failed": "FAIL"}[e["status"]]
        extra = "; ".join(e["problems"] + e["notes"])
        print("%s %s -> %s%s%s" % (flag, os.path.basename(src), os.path.basename(e["output"] or "-"),
                                   " [tintable]" if e.get("tintable") else "", ("  (" + extra + ")") if extra else ""))
    print("Summary: %s" % ", ".join("%d %s" % (v, k) for k, v in counts.items() if v))
    if args.report:
        with open(args.report, "w") as fh:
            json.dump(report, fh, indent=2)
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
