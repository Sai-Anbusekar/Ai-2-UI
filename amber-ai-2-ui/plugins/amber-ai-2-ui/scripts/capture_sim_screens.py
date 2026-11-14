#!/usr/bin/env python3
"""Capture simulator screenshots of app screens and build a side-by-side page.

Opens each screen directly through the app's debug launch argument
`-start-route <value>` (see the architecture references), takes a screenshot,
scales it to the HTML viewport width so it lines up with the HTML reference,
and writes comparison.html showing HTML | native for every pair.

routes.json:
  [
    {"name": "02_login__initial", "route": null, "html": "HTML_Analysis/Screenshots/Login/02_login__initial.png"},
    {"name": "05_home__initial", "route": "home", "args": ["-mock-scenario", "accounts=empty"],
     "html": "HTML_Analysis/Screenshots/Home/05_home__initial.png"}
  ]
"route": null launches the app normally (entry screen). "html" paths are relative to --root.

Usage:
  python3 capture_sim_screens.py --udid <UDID> --bundle-id <id> --app <path/to/App.app> \
      --routes routes.json --out <out>/Visual_QA/round_1 --root <out> [--width 393] [--wait 2.5]

Requires Xcode command line tools (xcrun simctl, sips). Python 3.9+, stdlib only.
"""
import argparse
import html
import json
import os
import subprocess
import sys
import time


def run(cmd, check=True):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if check and proc.returncode != 0:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd), proc.stderr.strip() or proc.stdout.strip()))
    return proc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--udid", required=True)
    ap.add_argument("--bundle-id", required=True)
    ap.add_argument("--app", help="Built .app to (re)install first")
    ap.add_argument("--routes", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--root", default=".", help="Base folder for the 'html' paths in routes.json")
    ap.add_argument("--width", type=int, default=393, help="Scale screenshots to this width (HTML viewport width)")
    ap.add_argument("--wait", type=float, default=2.5, help="Seconds to wait after launch (mock latency + animations)")
    ap.add_argument("--base-args", default="-use-mock-api -ui-testing", help="Launch arguments for every screen")
    args = ap.parse_args()

    routes = json.load(open(args.routes))
    os.makedirs(args.out, exist_ok=True)

    run(["xcrun", "simctl", "boot", args.udid], check=False)  # already booted is fine
    run(["xcrun", "simctl", "bootstatus", args.udid, "-b"], check=False)
    run(["xcrun", "simctl", "status_bar", args.udid, "override", "--time", "9:41", "--batteryState", "charged",
         "--batteryLevel", "100", "--cellularBars", "4", "--wifiBars", "3"], check=False)
    if args.app:
        run(["xcrun", "simctl", "install", args.udid, args.app])

    results = []
    for item in routes:
        name = item["name"]
        launch = ["xcrun", "simctl", "launch", "--terminate-running-process", args.udid, args.bundle_id]
        launch += args.base_args.split()
        if item.get("route"):
            launch += ["-start-route", item["route"]]
        launch += item.get("args", [])
        entry = {"name": name, "route": item.get("route"), "html": item.get("html")}
        try:
            run(launch)
            time.sleep(item.get("wait", args.wait))
            shot = os.path.join(args.out, name + ".png")
            run(["xcrun", "simctl", "io", args.udid, "screenshot", "--type=png", shot])
            if args.width:
                run(["sips", "--resampleWidth", str(args.width), shot, "--out", shot])
            entry["native"] = shot
            print("captured %s" % shot)
        except RuntimeError as err:
            entry["error"] = str(err)
            print("FAILED %s: %s" % (name, err), file=sys.stderr)
        results.append(entry)

    run(["xcrun", "simctl", "terminate", args.udid, args.bundle_id], check=False)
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
                 "<h1>HTML vs native</h1>%s" % (args.width or 393, "".join(rows)))
    print("Wrote %s and captures.json (%d ok, %d failed)" % (
        page, sum("native" in r for r in results), sum("error" in r for r in results)))


if __name__ == "__main__":
    main()
