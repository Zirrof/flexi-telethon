"""HTTP layer: JSON API under /api, static frontend for everything else.

Standard library only (http.server), so the demo runs on any machine with
Python 3.9+ and nothing to install.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, List, Optional, Tuple
from urllib.parse import urlparse

from .service import BadRequest, FlexiService, NotFound

MAX_BODY = 64 * 1024
Route = Tuple[str, "re.Pattern[str]", Callable]


def build_routes(svc: FlexiService) -> List[Route]:
    def r(method: str, pattern: str, fn: Callable) -> Route:
        return method, re.compile("^" + pattern + "$"), fn

    member = r"/api/members/(?P<mid>[a-z0-9_-]+)"
    return [
        r("GET", "/api/health", lambda **_: {"ok": True}),
        r("GET", "/api/catalog", lambda **_: svc.catalog()),
        r("GET", "/api/members", lambda **_: svc.members()),
        r("POST", "/api/quote", lambda body, **_: svc.quote_plan(body.get("spec"), body.get("demo_options"))),
        r("GET", member, lambda mid, **_: svc.account(mid)),
        r("POST", member + "/subscribe", lambda mid, body, **_:
          svc.subscribe(mid, body.get("spec"), body.get("demo_options"))),
        r("POST", member + "/next-plan", lambda mid, body, **_:
          svc.set_next_plan(mid, body.get("spec"), body.get("demo_options"))),
        r("POST", member + "/topup/quote", lambda mid, body, **_: svc.quote_topup(mid, body.get("spec"))),
        r("POST", member + "/topup", lambda mid, body, **_: svc.topup(mid, body.get("spec"))),
        r("GET", member + "/conversion", lambda mid, **_: svc.conversion_options(mid)),
        r("POST", member + "/conversion/quote", lambda mid, body, **_: svc.quote_conversion(mid, body)),
        r("POST", member + "/conversion", lambda mid, body, **_: svc.convert(mid, body.get("quoteId"))),
        r("GET", member + "/invoices", lambda mid, **_: svc.invoices(mid)),
        r("GET", r"/api/invoices/(?P<number>[A-Z0-9-]+)", lambda number, **_: svc.invoice(number)),
        r("GET", "/api/operator/overview", lambda **_: svc.overview()),
        r("PUT", "/api/operator/rate-card", lambda body, **_: svc.update_rate_card(body)),
        r("POST", "/api/demo/advance", lambda body, **_: svc.advance(body.get("days"))),
        r("POST", "/api/demo/reset", lambda **_: (svc.reset(), {"ok": True})[1]),
    ]


def make_handler(svc: FlexiService, web_root: str):
    routes = build_routes(svc)
    web_root = os.path.realpath(web_root)

    class Handler(BaseHTTPRequestHandler):
        server_version = "Flexi/1.0"

        def log_message(self, fmt, *args):  # quieter console: API calls only
            if self.path.startswith("/api/"):
                super().log_message(fmt, *args)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_PUT(self):
            self._dispatch("PUT")

        def do_DELETE(self):
            self._dispatch("DELETE")

        def do_PATCH(self):
            self._dispatch("PATCH")

        # -- plumbing ------------------------------------------------------
        def _dispatch(self, method: str) -> None:
            path = urlparse(self.path).path
            if not path.startswith("/api/"):
                if method != "GET":
                    return self._json(405, {"error": {"code": "method_not_allowed", "message": "method not allowed"}})
                return self._static(path)
            matched_path = False
            for m, pattern, fn in routes:
                match = pattern.match(path)
                if not match:
                    continue
                matched_path = True
                if m != method:
                    continue
                try:
                    body = self._body() if method in ("POST", "PUT") else {}
                    return self._json(200, fn(body=body, **match.groupdict()))
                except BadRequest as e:
                    return self._json(422, {"error": {"code": e.code, "message": e.message, "details": e.details}})
                except NotFound as e:
                    return self._json(404, {"error": {"code": "not_found", "message": str(e)}})
                except ValueError as e:
                    return self._json(400, {"error": {"code": "invalid_request", "message": str(e)}})
                except Exception:  # never leak a stack trace to the client
                    traceback.print_exc()
                    return self._json(500, {"error": {"code": "server_error", "message": "unexpected error"}})
            if matched_path:
                return self._json(405, {"error": {"code": "method_not_allowed", "message": "method not allowed"}})
            return self._json(404, {"error": {"code": "not_found", "message": "unknown endpoint"}})

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError("request body too large")
            if not length:
                return {}
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ValueError("body must be valid JSON")
            if not isinstance(data, dict):
                raise ValueError("body must be a JSON object")
            return data

        def _json(self, status: int, payload) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _static(self, path: str) -> None:
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            full = os.path.realpath(os.path.join(web_root, rel))
            if not full.startswith(web_root + os.sep) or not os.path.isfile(full):
                full = os.path.join(web_root, "index.html")  # SPA fallback
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
                ctype += "; charset=utf-8"
            with open(full, "rb") as fh:
                raw = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(raw)

    return Handler


def serve(svc: FlexiService, web_root: str, host: str = "127.0.0.1", port: int = 8000,
          ready: Optional[Callable[[ThreadingHTTPServer], None]] = None) -> None:
    mimetypes.add_type("application/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    httpd = ThreadingHTTPServer((host, port), make_handler(svc, web_root))
    httpd.daemon_threads = True
    if ready:
        ready(httpd)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
