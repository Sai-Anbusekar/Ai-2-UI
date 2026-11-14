#!/usr/bin/env python3
"""Drive the locally installed Google Chrome (headless) without downloads.

Fallback for when the Playwright MCP server is unavailable. Chrome keeps
running between commands, so the page state persists while you explore:

  chrome_cdp.py start --url http://127.0.0.1:8777/index.html [--width 393 --height 852 --dpr 2]
  chrome_cdp.py run plan.json            # or: run - < plan.json, or: run --steps '[...]'
  chrome_cdp.py stop

A plan is a JSON list of steps, executed in order:
  {"eval": "js expression"}                      -> result printed (JSON)
  {"eval": "...", "save": "out.json"}            -> result written to a file
  {"evalFile": "measure_screen.js", "save": "m.json"}   (file holds a function; it is called)
  {"click": "css selector"}                      -> el.click() on the first match
  {"tap": [x, y]}                                -> real mouse press/release at viewport point
  {"type": "text", "into": "css selector"}       -> focus + set value + input/change events
  {"key": "Enter"}                               -> key press on the focused element
  {"scrollTo": 600, "in": "css selector"}        -> scroll window (or element) to y
  {"wait": 0.4}                                  -> seconds
  {"screenshot": "path.png"}                     -> current viewport
  {"screenshot": "path.png", "fullPage": true}   -> whole document height
  {"screenshot": "path.png", "selector": "#el"}  -> one element (e.g. an icon at 3x via --dpr 3)
  {"navigate": "url"}  {"reload": true}
  {"console": true}                              -> console messages and JS errors collected since start

Stdlib only (Python 3.9+). macOS: finds Chrome in /Applications.
"""
import argparse
import base64
import json
import os
import random
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

STATE = os.path.join(tempfile.gettempdir(), "html2app_chrome_cdp.json")
CHROME_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]


class WebSocket(object):
    """Minimal RFC 6455 client (text frames, client masking, fragmentation)."""

    def __init__(self, url, timeout=60):
        assert url.startswith("ws://")
        rest = url[5:]
        hostport, path = rest.split("/", 1)
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET /%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (path, hostport, key))
        self.sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("websocket handshake failed")
            resp += chunk
        if b" 101 " not in resp.split(b"\r\n", 1)[0]:
            raise RuntimeError("websocket handshake refused: %r" % resp[:200])
        self.buf = resp.split(b"\r\n\r\n", 1)[1]

    def send(self, text):
        data = text.encode()
        header = bytearray([0x81])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + mask + masked)

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise RuntimeError("websocket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self):
        message = b""
        while True:
            b1, b2 = self._read(2)
            fin, opcode = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            if b2 & 0x80:
                mask = self._read(4)
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(self._read(n)))
            else:
                payload = self._read(n)
            if opcode == 0x8:
                raise RuntimeError("websocket closed by browser")
            if opcode == 0x9:  # ping -> ignore (Chrome rarely pings)
                continue
            message += payload
            if fin:
                return message.decode("utf-8", "replace")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class CDP(object):
    def __init__(self, ws_url, metrics=None):
        self.ws = WebSocket(ws_url)
        self.next_id = 0
        self.events = []
        if metrics:
            # Headless windows cannot be narrower than ~500 px, so emulate the phone viewport.
            # Overrides belong to this connection, so every command re-applies them.
            self.call("Emulation.setDeviceMetricsOverride", {
                "width": int(metrics["width"]), "height": int(metrics["height"]),
                "deviceScaleFactor": float(metrics["dpr"]), "mobile": True})
            self.call("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 5})

    def call(self, method, params=None, timeout=60):
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("%s: %s" % (method, msg["error"].get("message")))
                return msg.get("result", {})
            if "method" in msg:
                self.events.append(msg)
        raise RuntimeError("timeout waiting for %s" % method)

    def evaluate(self, expression, await_promise=True):
        res = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True,
                                             "awaitPromise": await_promise, "userGesture": True})
        if res.get("exceptionDetails"):
            det = res["exceptionDetails"]
            raise RuntimeError("JS error: %s" % (det.get("exception", {}).get("description") or det.get("text")))
        return res.get("result", {}).get("value")


def http_json(port, path, method="GET"):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method=method)
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode())


def load_state():
    if not os.path.exists(STATE):
        sys.exit("Chrome is not running. Run: chrome_cdp.py start --url <url>")
    return json.load(open(STATE))


def page_ws(port):
    pages = [t for t in http_json(port, "/json") if t.get("type") == "page"]
    if not pages:
        sys.exit("No page target found")
    return pages[0]["webSocketDebuggerUrl"]


CONSOLE_HOOK = r"""
(() => { if (window.__h2aLog) return; window.__h2aLog = [];
  const push = (t, a) => { try { window.__h2aLog.push(t + ': ' + [...a].map(x => typeof x === 'object' ? JSON.stringify(x) : String(x)).join(' ')); } catch (e) {} };
  ['log','warn','error'].forEach(k => { const o = console[k]; console[k] = function () { push(k, arguments); return o.apply(console, arguments); }; });
  window.addEventListener('error', e => push('uncaught', [e.message + ' @' + (e.filename || '') + ':' + (e.lineno || '')]));
  window.addEventListener('unhandledrejection', e => push('rejection', [String(e.reason)]));
})()
"""


def cmd_start(args):
    chrome = next((p for p in CHROME_PATHS if os.path.exists(p)), None)
    if not chrome:
        sys.exit("No Chrome/Chromium/Edge/Brave found in /Applications")
    if os.path.exists(STATE):
        cmd_stop(args, quiet=True)
    port = args.port or random.randint(9300, 9399)
    profile = tempfile.mkdtemp(prefix="h2a-chrome-")
    proc = subprocess.Popen([
        chrome, "--headless=new", "--remote-debugging-port=%d" % port, "--user-data-dir=" + profile,
        "--window-size=%d,%d" % (args.width, args.height), "--force-device-scale-factor=%s" % args.dpr,
        "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--disable-background-networking", "--mute-audio", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(100):
        try:
            http_json(port, "/json/version")
            break
        except Exception:
            time.sleep(0.1)
    else:
        proc.kill()
        sys.exit("Chrome did not start")
    json.dump({"pid": proc.pid, "port": port, "profile": profile, "width": args.width, "height": args.height,
               "dpr": args.dpr}, open(STATE, "w"))
    cdp = CDP(page_ws(port), {"width": args.width, "height": args.height, "dpr": args.dpr})
    cdp.call("Page.enable")
    cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": CONSOLE_HOOK})
    cdp.call("Page.navigate", {"url": args.url})
    time.sleep(args.settle)
    size = cdp.evaluate("[innerWidth, innerHeight, devicePixelRatio, document.readyState, document.title]")
    cdp.ws.close()
    print(json.dumps({"started": True, "port": port, "viewport": size}))


def cmd_stop(args, quiet=False):
    if not os.path.exists(STATE):
        if not quiet:
            print("not running")
        return
    st = json.load(open(STATE))
    try:
        os.killpg(st["pid"], signal.SIGTERM)
    except Exception:
        try:
            os.kill(st["pid"], signal.SIGTERM)
        except Exception:
            pass
    time.sleep(0.5)
    shutil.rmtree(st.get("profile", ""), ignore_errors=True)
    os.remove(STATE)
    if not quiet:
        print("stopped")


def screenshot(cdp, path, full=False, selector=None):
    params = {"format": "png"}
    if selector:
        rect = cdp.evaluate("(() => { const e = document.querySelector(%s); if (!e) return null; e.scrollIntoView({block:'center'});"
                            " const r = e.getBoundingClientRect(); return [r.left + scrollX, r.top + scrollY, r.width, r.height]; })()"
                            % json.dumps(selector))
        if not rect:
            raise RuntimeError("selector not found: %s" % selector)
        params["clip"] = {"x": rect[0], "y": rect[1], "width": max(1, rect[2]), "height": max(1, rect[3]), "scale": 1}
        params["captureBeyondViewport"] = True
    elif full:
        w, h = cdp.evaluate("[document.documentElement.scrollWidth, Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)]")
        params["clip"] = {"x": 0, "y": 0, "width": w, "height": h, "scale": 1}
        params["captureBeyondViewport"] = True
    data = cdp.call("Page.captureScreenshot", params, timeout=120)["data"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(base64.b64decode(data))
    return path


def cmd_run(args):
    st = load_state()
    if args.steps:
        steps = json.loads(args.steps)
    elif args.plan == "-":
        steps = json.load(sys.stdin)
    else:
        steps = json.load(open(args.plan))
    cdp = CDP(page_ws(st["port"]), st)
    time.sleep(0.15)  # let layout settle at the phone size
    results = []
    for i, step in enumerate(steps):
        out = {"step": i}
        try:
            if "eval" in step or "evalFile" in step:
                expr = step.get("eval")
                if "evalFile" in step:
                    src = open(step["evalFile"]).read()
                    src = "\n".join(l for l in src.splitlines() if not l.strip().startswith("//"))
                    expr = "(%s)()" % src.strip()
                value = cdp.evaluate(expr)
                if step.get("save"):
                    os.makedirs(os.path.dirname(os.path.abspath(step["save"])), exist_ok=True)
                    with open(step["save"], "w") as fh:
                        json.dump(value, fh, indent=2)
                    out["saved"] = step["save"]
                else:
                    out["value"] = value
            elif "click" in step:
                ok = cdp.evaluate("(() => { const e = document.querySelector(%s); if (!e) return false; e.scrollIntoView({block:'center'}); e.click(); return true; })()"
                                  % json.dumps(step["click"]))
                if not ok:
                    raise RuntimeError("selector not found: %s" % step["click"])
                out["clicked"] = step["click"]
            elif "tap" in step:
                x, y = step["tap"]
                for t in ("mousePressed", "mouseReleased"):
                    cdp.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1})
                out["tapped"] = step["tap"]
            elif "type" in step:
                ok = cdp.evaluate("(() => { const e = document.querySelector(%s); if (!e) return false; e.focus();"
                                  " const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value');"
                                  " if (setter && setter.set) setter.set.call(e, %s); else e.value = %s;"
                                  " e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); return true; })()"
                                  % (json.dumps(step["into"]), json.dumps(step["type"]), json.dumps(step["type"])))
                if not ok:
                    raise RuntimeError("selector not found: %s" % step["into"])
                out["typed"] = step["into"]
            elif "key" in step:
                for t in ("keyDown", "keyUp"):
                    cdp.call("Input.dispatchKeyEvent", {"type": t, "key": step["key"], "code": step["key"],
                                                        "windowsVirtualKeyCode": 13 if step["key"] == "Enter" else 0})
                out["key"] = step["key"]
            elif "scrollTo" in step:
                if step.get("in"):
                    cdp.evaluate("document.querySelector(%s).scrollTop = %d" % (json.dumps(step["in"]), step["scrollTo"]))
                else:
                    cdp.evaluate("window.scrollTo(0, %d)" % step["scrollTo"])
                out["scrolled"] = step["scrollTo"]
            elif "wait" in step:
                time.sleep(float(step["wait"]))
                out["waited"] = step["wait"]
            elif "screenshot" in step:
                out["screenshot"] = screenshot(cdp, step["screenshot"], step.get("fullPage"), step.get("selector"))
            elif "navigate" in step:
                cdp.call("Page.navigate", {"url": step["navigate"]})
                time.sleep(step.get("settle", 1.0))
                out["navigated"] = step["navigate"]
            elif "reload" in step:
                cdp.call("Page.reload", {"ignoreCache": True})
                time.sleep(step.get("settle", 1.0))
                out["reloaded"] = True
            elif "console" in step:
                out["console"] = cdp.evaluate("(window.__h2aLog || []).slice(-200)")
            else:
                raise RuntimeError("unknown step: %s" % step)
        except Exception as err:
            out["error"] = str(err)
            results.append(out)
            if not step.get("continueOnError", args.keep_going):
                break
            continue
        results.append(out)
    cdp.ws.close()
    print(json.dumps(results, indent=1, default=str)[:args.max_output])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--url", required=True)
    s.add_argument("--width", type=int, default=393)
    s.add_argument("--height", type=int, default=852)
    s.add_argument("--dpr", default="2")
    s.add_argument("--port", type=int)
    s.add_argument("--settle", type=float, default=1.5)
    r = sub.add_parser("run")
    r.add_argument("plan", nargs="?", default=None)
    r.add_argument("--steps")
    r.add_argument("--keep-going", action="store_true")
    r.add_argument("--max-output", type=int, default=20000)
    sub.add_parser("stop")
    args = ap.parse_args()
    if args.cmd == "run" and not args.plan and not args.steps:
        ap.error("run needs a plan file, '-' or --steps")
    {"start": cmd_start, "run": cmd_run, "stop": cmd_stop}[args.cmd](args)


if __name__ == "__main__":
    main()
