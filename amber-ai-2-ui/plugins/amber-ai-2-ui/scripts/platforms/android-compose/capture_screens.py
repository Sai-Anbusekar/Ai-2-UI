#!/usr/bin/env python3
"""Capture Android emulator screenshots of app screens and build a side-by-side page.

The Android twin of scripts/capture_sim_screens.py. For each entry in routes.json it force-starts
MainActivity with the debug launch extras (see references/android-compose/PLATFORM.md):

  adb -s <serial> shell am start -S -W -n <package>/<activity> \
      --ez use_mock_api true --ez ui_testing true [--es start_route <route>] [extra args]

waits, grabs `adb exec-out screencap -p`, scales the PNG to the HTML viewport width with `sips`,
and writes comparison.html (HTML | native for every pair) and captures.json.

routes.json (same format as iOS; "args" are am-start arguments):
  [
    {"name": "02_login__initial", "route": null, "html": "HTML_Analysis/Screenshots/Login/02_login__initial.png"},
    {"name": "05_home__empty", "route": "home", "args": ["--es", "mock_scenario", "accounts=empty"],
     "html": "HTML_Analysis/Screenshots/Home/05_home__empty.png", "wait": 3}
  ]
"route": null opens the entry screen. "html" paths are relative to --root.

Usage:
  python3 capture_screens.py --serial emulator-5554 --package com.example.shop \
      --routes routes.json --out <out>/Visual_QA/round_1 --root <out> [--width 393] [--wait 2.5] \
      [--apk app/build/outputs/apk/debug/app-debug.apk] [--activity .MainActivity] \
      [--match-dp-width] [--no-demo-mode]

--match-dp-width temporarily sets the display density so the device is --width dp wide (CSS px =
dp 1:1, e.g. Pixel 7: 1080 px at density 440 = 392.7 dp) and resets it at the end.
Demo mode (clock 09:41, full battery, no notifications) is enabled unless --no-demo-mode, and
switched off at the end.

Requires adb (Android SDK platform-tools; found via PATH, $ANDROID_HOME or ~/Library/Android/sdk)
and macOS `sips`. Python 3.9+, stdlib only.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time


def find_adb():
    found = shutil.which("adb")
    if found:
        return found
    for root in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                 os.path.expanduser("~/Library/Android/sdk"), os.path.expanduser("~/Android/Sdk")):
        if root:
            candidate = os.path.join(root, "platform-tools", "adb")
            if os.path.exists(candidate):
                return candidate
    sys.exit("adb not found: add <sdk>/platform-tools to PATH or set ANDROID_HOME")


class Adb:
    def __init__(self, path, serial):
        self.base = [path, "-s", serial]

    def run(self, args, check=True, binary=False, timeout=120):
        proc = subprocess.run(self.base + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        out = proc.stdout if binary else proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        if check and proc.returncode != 0:
            raise RuntimeError("adb %s failed: %s" % (" ".join(args), err.strip() or str(out)[:300]))
        return out, err, proc.returncode

    def shell(self, *args, check=True):
        return self.run(["shell"] + list(args), check=check)[0]


def run(cmd, check=True):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if check and proc.returncode != 0:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd), proc.stderr.strip() or proc.stdout.strip()))
    return proc


def wait_for_boot(adb, timeout=180):
    adb.run(["wait-for-device"], timeout=timeout)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if adb.shell("getprop", "sys.boot_completed", check=False).strip() == "1":
            return
        time.sleep(2)
    raise RuntimeError("device did not finish booting within %ds" % timeout)


def physical_width_px(adb):
    out = adb.shell("wm", "size")
    m = re.search(r"Physical size:\s*(\d+)x(\d+)", out)
    if not m:
        raise RuntimeError("cannot read `wm size`: %s" % out.strip())
    return int(m.group(1))


def demo_mode(adb, on):
    if on:
        adb.shell("settings", "put", "global", "sysui_demo_allowed", "1", check=False)
        cmds = [
            ["-e", "command", "enter"],
            ["-e", "command", "clock", "-e", "hhmm", "0941"],
            ["-e", "command", "battery", "-e", "level", "100", "-e", "plugged", "false"],
            ["-e", "command", "network", "-e", "wifi", "show", "-e", "level", "4"],
            ["-e", "command", "network", "-e", "mobile", "show", "-e", "datatype", "none", "-e", "level", "4"],
            ["-e", "command", "notifications", "-e", "visible", "false"],
        ]
    else:
        cmds = [["-e", "command", "exit"]]
    for extra in cmds:
        adb.shell("am", "broadcast", "-a", "com.android.systemui.demo", *extra, check=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", required=True, help="adb serial, e.g. emulator-5554 (see `adb devices`)")
    ap.add_argument("--package", required=True, help="applicationId")
    ap.add_argument("--activity", default=".MainActivity", help="Activity to start (default .MainActivity)")
    ap.add_argument("--apk", help="Debug APK to (re)install first")
    ap.add_argument("--routes", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--root", default=".", help="Base folder for the 'html' paths in routes.json")
    ap.add_argument("--width", type=int, default=393, help="Scale screenshots to this width (HTML viewport width)")
    ap.add_argument("--wait", type=float, default=2.5, help="Seconds to wait after launch (mock latency + animations)")
    ap.add_argument("--base-args", default="--ez use_mock_api true --ez ui_testing true",
                    help="am-start extras for every screen")
    ap.add_argument("--match-dp-width", action="store_true", help="Set density so the screen is --width dp wide")
    ap.add_argument("--no-demo-mode", action="store_true", help="Leave the status bar as it is")
    args = ap.parse_args()

    if not shutil.which("sips") and args.width:
        sys.exit("sips not found (macOS only); pass --width 0 to keep full-size screenshots")
    with open(args.routes) as fh:
        routes = json.load(fh)
    os.makedirs(args.out, exist_ok=True)
    adb = Adb(find_adb(), args.serial)
    wait_for_boot(adb)

    if args.apk:
        adb.run(["install", "-r", args.apk], timeout=300)
    density_changed = False
    if args.match_dp_width and args.width:
        density = round(physical_width_px(adb) * 160 / args.width)
        adb.shell("wm", "density", str(density))
        density_changed = True
        print("density set to %d (%d dp wide)" % (density, args.width))
    if not args.no_demo_mode:
        demo_mode(adb, True)

    component = "%s/%s" % (args.package, args.activity)
    results = []
    try:
        for item in routes:
            name = item["name"]
            cmd = ["am", "start", "-S", "-W", "-n", component] + args.base_args.split()
            if item.get("route"):
                cmd += ["--es", "start_route", item["route"]]
            cmd += [str(a) for a in item.get("args", [])]
            entry = {"name": name, "route": item.get("route"), "html": item.get("html")}
            try:
                out = adb.shell(*cmd)
                if "Error" in out:
                    raise RuntimeError(out.strip())
                time.sleep(item.get("wait", args.wait))
                png, _, _ = adb.run(["exec-out", "screencap", "-p"], binary=True)
                if not png.startswith(b"\x89PNG"):
                    raise RuntimeError("screencap did not return a PNG")
                shot = os.path.join(args.out, name + ".png")
                with open(shot, "wb") as fh:
                    fh.write(png)
                if args.width:
                    run(["sips", "--resampleWidth", str(args.width), shot, "--out", shot])
                entry["native"] = shot
                print("captured %s" % shot)
            except (RuntimeError, subprocess.TimeoutExpired) as err:
                entry["error"] = str(err)
                print("FAILED %s: %s" % (name, err), file=sys.stderr)
            results.append(entry)
    finally:
        adb.shell("am", "force-stop", args.package, check=False)
        if not args.no_demo_mode:
            demo_mode(adb, False)
        if density_changed:
            adb.shell("wm", "density", "reset", check=False)

    with open(os.path.join(args.out, "captures.json"), "w") as fh:
        json.dump(results, fh, indent=2)

    page = os.path.join(args.out, "comparison.html")
    rows = []
    for r in results:
        html_path = os.path.join(args.root, r["html"]) if r.get("html") else None
        cell = lambda p: ('<img src="%s">' % html.escape(os.path.relpath(p, args.out))) if p and os.path.exists(p) else "<em>missing</em>"
        rows.append("<section><h2>%s</h2><div class=pair><figure>%s<figcaption>HTML</figcaption></figure>"
                    "<figure>%s<figcaption>Native</figcaption></figure></div>%s</section>"
                    % (html.escape(r["name"]), cell(html_path), cell(r.get("native")),
                       "<p class=err>%s</p>" % html.escape(r["error"]) if r.get("error") else ""))
    with open(page, "w") as fh:
        fh.write("<!doctype html><meta charset=utf-8><title>Visual comparison</title><style>"
                 "body{font:14px -apple-system,sans-serif;margin:16px;background:#f4f4f5;color:#111}"
                 ".pair{display:flex;gap:16px;flex-wrap:wrap}figure{margin:0}img{width:%dpx;border:1px solid #ccc;background:#fff}"
                 "figcaption{text-align:center;color:#555}.err{color:#b00}h2{font-size:15px}</style>"
                 "<h1>HTML vs native (Android)</h1>%s" % (args.width or 393, "".join(rows)))
    print("Wrote %s and captures.json (%d ok, %d failed)" % (
        page, sum("native" in r for r in results), sum("error" in r for r in results)))


if __name__ == "__main__":
    main()
