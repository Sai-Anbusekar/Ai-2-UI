#!/usr/bin/env python3
"""Inventory and (optionally) live-test the endpoints in an API document.

Supported inputs: OpenAPI 3.x / Swagger 2.0 (JSON; YAML too if PyYAML is
installed, otherwise convert YAML to JSON first) and Postman Collection v2.x.

Two modes:
  inventory (default) - parse the document, print every endpoint with method,
                        params, request body and documented response fields.
  --live              - also send real requests to --base-url and compare the
                        responses with the documented schema.

Safety:
  * Only GET/HEAD/OPTIONS are sent unless --allow-write is given. Writes change
    real data: only pass --allow-write when the user explicitly approved it,
    and preferably only against a test/staging backend.
  * Secrets are read from environment variables (--header-env), never from the
    command line, and are never written into the report.

Usage:
  python3 -I probe_api.py --spec api.json --out <Documentation>/api_probe
  AUTH_HEADER="Authorization: Bearer xyz" python3 -I probe_api.py --spec api.json \
      --live --base-url https://staging.example.com --header-env AUTH_HEADER \
      [--params params.json] [--allow-write] [--timeout 15] --out <dir>

params.json supplies values for path/query placeholders and Postman variables:
  {"userId": "42", "baseUrl": "https://staging.example.com", "page": "1"}

Writes <out>/api_inventory.json, and with --live <out>/api_probe_results.json
plus <out>/api_probe_results.md.
"""
import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
HTTP_METHODS = ("get", "put", "post", "delete", "patch", "head", "options")


def load_doc(path):
    text = open(path, encoding="utf-8").read()
    try:
        return json.loads(text)
    except ValueError:
        try:
            import yaml  # type: ignore
        except ImportError:
            sys.exit("This looks like YAML and PyYAML is not installed. Convert it to JSON first.")
        return yaml.safe_load(text)


def resolve(doc, node, depth=0):
    if depth > 25 or not isinstance(node, dict):
        return node
    if "$ref" in node and isinstance(node["$ref"], str) and node["$ref"].startswith("#/"):
        target = doc
        for part in node["$ref"][2:].split("/"):
            target = target.get(part.replace("~1", "/").replace("~0", "~"), {}) if isinstance(target, dict) else {}
        return resolve(doc, target, depth + 1)
    return node


def schema_fields(doc, schema, prefix="", depth=0, out=None):
    """Flatten a JSON schema into {path: type}. Arrays add [] to the path."""
    out = {} if out is None else out
    schema = resolve(doc, schema or {})
    if depth > 12 or not isinstance(schema, dict):
        return out
    for key in ("allOf", "oneOf", "anyOf"):
        for sub in schema.get(key, []) or []:
            schema_fields(doc, sub, prefix, depth + 1, out)
    typ = schema.get("type")
    if typ == "array" or "items" in schema:
        if prefix:
            out[prefix] = "array"
        schema_fields(doc, schema.get("items", {}), prefix + "[]", depth + 1, out)
    elif typ == "object" or "properties" in schema:
        if prefix:
            out[prefix] = "object"
        for name, sub in (schema.get("properties") or {}).items():
            schema_fields(doc, sub, (prefix + "." if prefix else "") + name, depth + 1, out)
    elif typ and prefix:
        out[prefix] = typ
    return out


def json_fields(value, prefix="", out=None, depth=0):
    out = {} if out is None else out
    if depth > 12:
        return out
    if isinstance(value, dict):
        if prefix:
            out[prefix] = "object"
        for k, v in value.items():
            json_fields(v, (prefix + "." if prefix else "") + k, out, depth + 1)
    elif isinstance(value, list):
        if prefix:
            out[prefix] = "array"
        for item in value[:3]:
            json_fields(item, prefix + "[]", out, depth + 1)
    elif prefix:
        if isinstance(value, bool):
            out[prefix] = "boolean"
        elif isinstance(value, int):
            out[prefix] = "integer"
        elif isinstance(value, float):
            out[prefix] = "number"
        elif value is None:
            out.setdefault(prefix, "null")
        else:
            out[prefix] = "string"
    return out


def parse_openapi(doc):
    endpoints = []
    servers = [s.get("url") for s in doc.get("servers", []) if isinstance(s, dict)]
    if not servers and doc.get("host"):
        scheme = (doc.get("schemes") or ["https"])[0]
        servers = ["%s://%s%s" % (scheme, doc["host"], doc.get("basePath", ""))]
    for path, item in (doc.get("paths") or {}).items():
        item = resolve(doc, item)
        shared = item.get("parameters", [])
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            params = [resolve(doc, p) for p in shared + op.get("parameters", [])]
            body_schema, body_example = None, None
            rb = resolve(doc, op.get("requestBody", {}))
            if rb:
                media = (rb.get("content") or {}).get("application/json") or next(iter((rb.get("content") or {}).values()), {})
                body_schema = media.get("schema")
                body_example = media.get("example")
            for p in params:
                if p.get("in") == "body":
                    body_schema = p.get("schema")
            responses = {}
            for code, resp in (op.get("responses") or {}).items():
                resp = resolve(doc, resp)
                schema = None
                if "content" in resp:
                    media = (resp.get("content") or {}).get("application/json") or next(iter((resp.get("content") or {}).values()), {})
                    schema = media.get("schema")
                elif "schema" in resp:
                    schema = resp["schema"]
                responses[str(code)] = {"description": resp.get("description"), "fields": schema_fields(doc, schema)}
            endpoints.append({
                "id": op.get("operationId") or "%s %s" % (method.upper(), path),
                "method": method.upper(),
                "path": path,
                "summary": op.get("summary") or op.get("description"),
                "tags": op.get("tags", []),
                "auth": bool(op.get("security", doc.get("security"))),
                "parameters": [{"name": p.get("name"), "in": p.get("in"), "required": p.get("required", False),
                                "type": (resolve(doc, p.get("schema", {})) or {}).get("type") or p.get("type"),
                                "example": p.get("example")} for p in params if p.get("in") != "body"],
                "request_body_fields": schema_fields(doc, body_schema),
                "request_body_example": body_example,
                "responses": responses,
            })
    return servers, endpoints


def parse_postman(doc):
    endpoints = []

    def walk(items, folder):
        for it in items:
            if "item" in it:
                walk(it["item"], folder + [it.get("name", "")])
                continue
            req = it.get("request")
            if not isinstance(req, dict):
                continue
            url = req.get("url")
            raw = url.get("raw") if isinstance(url, dict) else url
            query = url.get("query", []) if isinstance(url, dict) else []
            body = req.get("body") or {}
            body_fields, body_example = {}, None
            if body.get("mode") == "raw" and body.get("raw"):
                try:
                    body_example = json.loads(re.sub(r"{{\s*\w+\s*}}", "0", body["raw"]))
                    body_fields = json_fields(body_example)
                except ValueError:
                    body_example = body["raw"]
            responses = {}
            for ex in it.get("response", []) or []:
                code = str(ex.get("code", "example"))
                try:
                    responses[code] = {"description": ex.get("name"), "fields": json_fields(json.loads(ex.get("body") or "null"))}
                except ValueError:
                    responses[code] = {"description": ex.get("name"), "fields": {}}
            path = re.sub(r"^https?://[^/]+|^{{\s*\w+\s*}}", "", (raw or "").split("?")[0]) or "/"
            endpoints.append({
                "id": "/".join(folder + [it.get("name", "")]).strip("/"),
                "method": (req.get("method") or "GET").upper(),
                "path": path,
                "raw_url": raw,
                "summary": req.get("description") if isinstance(req.get("description"), str) else None,
                "tags": folder,
                "auth": bool(req.get("auth") or doc.get("auth")),
                "parameters": [{"name": q.get("key"), "in": "query", "required": not q.get("disabled", False),
                                "example": q.get("value")} for q in query]
                              + [{"name": n, "in": "path", "required": True} for n in re.findall(r"/:(\w+)", path)],
                "headers": [h.get("key") for h in req.get("header", []) or []],
                "request_body_fields": body_fields,
                "request_body_example": body_example,
                "responses": responses,
            })

    walk(doc.get("item", []), [])
    variables = {v.get("key"): v.get("value") for v in doc.get("variable", []) or []}
    servers = [v for k, v in variables.items() if k and "url" in k.lower() and v]
    return servers, endpoints


def fill(template, params):
    missing = []

    def sub(m):
        key = m.group(1) or m.group(2) or m.group(3)
        if key in params:
            return urllib.parse.quote(str(params[key]), safe="")
        missing.append(key)
        return m.group(0)
    return re.sub(r"{{\s*(\w+)\s*}}|{(\w+)}|/:(\w+)", lambda m: ("/" if m.group(3) else "") + sub(m), template), missing


def probe(ep, base_url, headers, params, timeout, allow_write, ctx):
    result = {"id": ep["id"], "method": ep["method"], "path": ep["path"]}
    if ep["method"] not in SAFE_METHODS and not allow_write:
        result.update(status="SKIPPED", reason="write method; rerun with --allow-write after user approval")
        return result
    path, missing = fill(ep.get("path", "/"), params)
    if missing:
        result.update(status="NOT_TESTED", reason="no value for: %s (add to --params)" % ", ".join(sorted(set(missing))))
        return result
    query = {p["name"]: params.get(p["name"], p.get("example")) for p in ep.get("parameters", [])
             if p.get("in") == "query" and (p["name"] in params or p.get("example") is not None)}
    url = base_url.rstrip("/") + "/" + path.lstrip("/")
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = None
    req_headers = {"Accept": "application/json"}
    req_headers.update(headers)
    if ep["method"] in ("POST", "PUT", "PATCH"):
        body = params.get("body:" + ep["id"], ep.get("request_body_example"))
        if body is not None:
            data = json.dumps(body).encode()
            req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=ep["method"], headers=req_headers)
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            code, raw, ctype = resp.status, resp.read(2_000_000), resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as err:
        code, raw, ctype = err.code, err.read(200_000), err.headers.get("Content-Type", "") if err.headers else ""
    except Exception as err:  # DNS, TLS, timeout, refused
        result.update(status="FAILED", reason="%s: %s" % (type(err).__name__, err), latency_ms=int((time.time() - started) * 1000))
        return result
    result.update(http_status=code, latency_ms=int((time.time() - started) * 1000), content_type=ctype,
                  url=url.split("?")[0])
    body = None
    if raw:
        try:
            body = json.loads(raw.decode("utf-8", "ignore"))
        except ValueError:
            body = None
    if 200 <= code < 300:
        result["status"] = "OK"
    elif code in (401, 403):
        result["status"] = "AUTH_ERROR"
    elif 400 <= code < 500:
        result["status"] = "CLIENT_ERROR"
    else:
        result["status"] = "SERVER_ERROR"
    documented = {}
    for rcode, resp in ep.get("responses", {}).items():
        if rcode == str(code) or (rcode.lower() in ("2xx", "default") and 200 <= code < 300):
            documented = resp.get("fields", {})
            break
    if body is not None and 200 <= code < 300:
        actual = json_fields(body)
        result["json"] = True
        if documented:
            result["documented_but_missing"] = sorted(k for k in documented if k not in actual)
            result["undocumented_fields"] = sorted(k for k in actual if k not in documented)
            result["type_mismatches"] = sorted(
                "%s: documented %s, got %s" % (k, documented[k], actual[k]) for k in documented
                if k in actual and actual[k] != "null" and documented[k] != actual[k]
                and not (documented[k] == "number" and actual[k] == "integer"))
            if result["documented_but_missing"] or result["type_mismatches"]:
                result["status"] = "SCHEMA_MISMATCH"
        else:
            result["note"] = "no documented response schema to compare"
    elif 200 <= code < 300 and raw and "json" in ctype:
        result["json"] = False
        result["status"] = "INVALID_JSON"
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--base-url")
    ap.add_argument("--header-env", action="append", default=[], help="Env var holding 'Header-Name: value'")
    ap.add_argument("--params", help="JSON file with placeholder values")
    ap.add_argument("--allow-write", action="store_true")
    ap.add_argument("--timeout", type=float, default=15)
    ap.add_argument("--insecure", action="store_true", help="Skip TLS verification (self-signed staging certs)")
    args = ap.parse_args()

    doc = load_doc(args.spec)
    if "openapi" in doc or "swagger" in doc or "paths" in doc:
        kind = "openapi"
        servers, endpoints = parse_openapi(doc)
    elif "item" in doc and "info" in doc:
        kind = "postman"
        servers, endpoints = parse_postman(doc)
    else:
        sys.exit("Unrecognised API document (expected OpenAPI/Swagger or Postman collection JSON)")

    os.makedirs(args.out, exist_ok=True)
    inventory = {"spec": os.path.basename(args.spec), "format": kind, "servers": servers, "endpoint_count": len(endpoints),
                 "endpoints": endpoints}
    with open(os.path.join(args.out, "api_inventory.json"), "w") as fh:
        json.dump(inventory, fh, indent=2, default=str)
    print("%s document: %d endpoints, servers: %s" % (kind, len(endpoints), ", ".join(servers) or "none listed"))
    for ep in endpoints:
        print("  %-7s %s" % (ep["method"], ep["path"]))

    if not args.live:
        print("Inventory only. Live testing needs --live --base-url (and credentials via --header-env).")
        return
    if not args.base_url:
        sys.exit("--live requires --base-url")
    headers = {}
    for env in args.header_env:
        val = os.environ.get(env)
        if not val or ":" not in val:
            sys.exit("Env var %s must hold 'Header-Name: value'" % env)
        k, v = val.split(":", 1)
        headers[k.strip()] = v.strip()
    params = json.load(open(args.params)) if args.params else {}
    params.setdefault("baseUrl", args.base_url)
    ctx = ssl._create_unverified_context() if args.insecure else None

    results = [probe(ep, args.base_url, headers, params, args.timeout, args.allow_write, ctx) for ep in endpoints]
    with open(os.path.join(args.out, "api_probe_results.json"), "w") as fh:
        json.dump({"base_url": args.base_url, "tested_at": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results}, fh, indent=2)
    lines = ["| Method | Path | Result | HTTP | ms | Notes |", "|---|---|---|---|---|---|"]
    for r in results:
        notes = r.get("reason") or "; ".join(filter(None, [
            ("missing: " + ", ".join(r["documented_but_missing"][:6])) if r.get("documented_but_missing") else "",
            ("types: " + ", ".join(r["type_mismatches"][:4])) if r.get("type_mismatches") else "",
            r.get("note", "")]))
        lines.append("| %s | `%s` | %s | %s | %s | %s |" % (r["method"], r["path"], r["status"], r.get("http_status", ""),
                                                     r.get("latency_ms", ""), notes.replace("|", "/")))
    with open(os.path.join(args.out, "api_probe_results.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    print("Live results: " + ", ".join("%s=%d" % kv for kv in sorted(summary.items())))


if __name__ == "__main__":
    main()
