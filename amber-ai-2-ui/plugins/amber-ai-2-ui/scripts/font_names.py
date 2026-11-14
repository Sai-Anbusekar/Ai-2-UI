#!/usr/bin/env python3
"""Print family, style, weight and PostScript name of TTF/OTF fonts.

SwiftUI's Font.custom / UIFont(name:) need the PostScript name (name ID 6),
which often differs from the file name ("Inter-SemiBold" vs "Inter_600.ttf").

Usage: python3 font_names.py <font files or folders>...
Stdlib only.
"""
import os
import struct
import sys


def read_names(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] == b"ttcf":
        return {"error": "font collection (.ttc) not supported; extract single fonts"}
    num_tables = struct.unpack(">H", data[4:6])[0]
    tables = {}
    for i in range(num_tables):
        tag, _, offset, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        tables[tag] = (offset, length)
    result = {}
    if b"name" in tables:
        off, _ = tables[b"name"]
        _, count, string_off = struct.unpack(">HHH", data[off:off + 6])
        wanted = {1: "family", 2: "subfamily", 4: "full_name", 6: "postscript_name", 16: "typographic_family", 17: "typographic_subfamily"}
        for i in range(count):
            pid, eid, lid, nid, length, offset = struct.unpack(">HHHHHH", data[off + 6 + 12 * i:off + 18 + 12 * i])
            if nid not in wanted:
                continue
            english = (pid == 3 and lid == 0x409) or (pid == 1 and lid == 0)
            if wanted[nid] in result and not english:
                continue
            raw = data[off + string_off + offset:off + string_off + offset + length]
            text = raw.decode("utf-16-be", "ignore") if pid in (0, 3) else raw.decode("latin-1", "ignore")
            if text:
                result[wanted[nid]] = text
    if b"OS/2" in tables:
        off, _ = tables[b"OS/2"]
        result["weight_class"] = struct.unpack(">H", data[off + 4:off + 6])[0]
    return result


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    paths = []
    for arg in sys.argv[1:]:
        if os.path.isdir(arg):
            paths += [os.path.join(arg, f) for f in sorted(os.listdir(arg))]
        else:
            paths.append(arg)
    print("%-40s %-28s %-14s %-6s %s" % ("file", "family", "style", "weight", "PostScript name"))
    for path in paths:
        if os.path.splitext(path)[1].lower() not in (".ttf", ".otf"):
            continue
        try:
            n = read_names(path)
        except Exception as err:  # malformed font
            print("%-40s ERROR %s" % (os.path.basename(path), err))
            continue
        if "error" in n:
            print("%-40s %s" % (os.path.basename(path), n["error"]))
            continue
        print("%-40s %-28s %-14s %-6s %s" % (
            os.path.basename(path)[:40], n.get("typographic_family", n.get("family", "?"))[:28],
            n.get("typographic_subfamily", n.get("subfamily", "?"))[:14], n.get("weight_class", "?"),
            n.get("postscript_name", "?")))


if __name__ == "__main__":
    main()
