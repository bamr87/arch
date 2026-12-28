#!/usr/bin/env python3
"""Check a running studio from outside, with the standard library only.

Usage: python3 tools/smoke.py [http://127.0.0.1:8121]
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8121").rstrip("/")
MODEL = {
    "name": "Smoke",
    "elements": [
        {"id": "a", "kind": "system", "type": "system", "name": "A"},
        {"id": "b", "kind": "container", "type": "service", "name": "B", "parent": "a"},
    ],
    "operations": [{"element": "b", "method": "GET", "path": "/things"}],
}


def call(method: str, path: str, body: object = None, **headers: str) -> tuple[int, bytes]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json", **headers}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def main() -> int:
    failed = 0

    def check(name: str, ok: bool) -> None:
        nonlocal failed
        failed += not ok
        print(("ok    " if ok else "FAIL  ") + name)

    check("it is alive", call("GET", "/healthz")[0] == 200)
    check("it is ready", call("GET", "/readyz")[0] == 200)
    status, body = call("GET", "/version")
    check(f"it names its version {body.decode()}", status == 200)
    status, body = call("GET", "/")
    check("it serves the studio", status == 200 and b'id="root"' in body)
    status, body = call("GET", "/api/v1/library")
    check("the library is there", status == 200 and len(json.loads(body)["items"]) > 30)
    status, body = call("GET", "/api/v1/library/reference/arch")
    check("it can show its own design", status == 200 and json.loads(body)["title"] == "arch")
    check("another host name is refused", call("GET", "/api/v1/models", Host="evil.example")[0] == 400)

    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    status, body = call("POST", "/mcp", ask, Accept="application/json, text/event-stream")
    check("agents get their tools", status == 200 and len(json.loads(body)["result"]["tools"]) > 15)

    status, body = call("POST", "/api/v1/models", {"id": "smoke-test", "model": MODEL})
    check("a model is saved", status == 201)
    status, body = call("POST", "/api/v1/files", {"model": MODEL, "generator": "fastapi"})
    check("code is generated", status == 200 and len(json.loads(body)["files"]) > 3)
    status, body = call("POST", "/api/v1/archives", {"model": MODEL, "generator": "site"})
    check("a site is made, with its style and font", status == 200 and b"site.css" in body and b"woff2" in body)
    check("the model is deleted", call("DELETE", "/api/v1/models/smoke-test")[0] == 204)
    check("and is gone", call("GET", "/api/v1/models/smoke-test")[0] == 404)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
