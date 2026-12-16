"""LanternWrt's local HTTP server."""

import argparse
import json
import mimetypes
import os
import re
import signal
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import SubprocessError
from urllib.parse import parse_qs, urlsplit

from . import probes
from .access import Access
from .monitor import Monitor
from .router import (
    RouterError,
    UnconfirmedApply,
    apply_network_config,
    apply_wifi,
    read_router,
    rpc,
)

STATIC = Path(__file__).with_name("static")
DEMO = Path(__file__).with_name("demo.json")


class State:
    def __init__(self, demo, origins):
        self.demo = demo
        self.origins = origins
        self.writes = not demo and os.environ.get("LANTERN_ENABLE_WRITES") == "1"
        self.read_lock = threading.Lock()
        self.write_lock = threading.Lock()
        self.cached = None
        self.cached_at = 0
        self.pending = None
        self.access = None
        self.monitor = None
        self.diagnostic = threading.Lock()

    def start(self):
        self.writes = not self.demo and os.environ.get("LANTERN_ENABLE_WRITES") == "1"
        if not self.demo and not self.monitor:
            self.monitor = Monitor(self)
            self.monitor.start()

    def status(self):
        with self.read_lock:
            now = time.monotonic()
            if now - self.cached_at >= 1.5 or self.cached is None:
                data = json.loads(DEMO.read_text()) if self.demo else read_router()
                self.cached = {**data, "demo": self.demo, "writes": self.writes, "sampledAt": time.time()}
                self.cached_at = time.monotonic()
            return self.cached

    def snapshot(self):
        try:
            data = self.status()
        except (RouterError, ValueError, KeyError, OSError):
            if not self.cached:
                raise
            # Keep history reachable while SSH is down without stamping old data as a fresh sample.
            data = {**self.cached, "stale": True, "writes": False}
        return {
            **data,
            "monitor": self.monitor.status() if self.monitor else None,
            "reservations": os.getenv("LANTERN_RESTRICTED_RPC") != "1"
            or os.getenv("LANTERN_GATEWAY_V2") == "1",
        }

    def wifi(self, action, data):
        return self.change(action, data, wireless=True)

    def transaction_status(self):
        with self.write_lock:
            return self._pending_status()

    def _pending_status(self):
        remaining = max(0, int(self.pending[1] - time.monotonic() + 0.999)) if self.pending else 0
        if not remaining:
            self.pending = None
        return {"pending": self.pending is not None, "remaining": remaining}

    def change(self, action, data, *, wireless=False):
        with self.write_lock:
            if not self.writes:
                raise PermissionError
            self._pending_status()
            if action == "apply":
                if self.pending:
                    raise BlockingIOError
                try:
                    if wireless:
                        session = apply_wifi(data.get("id"), data.get("values"))
                    else:
                        session = apply_network_config(
                            data.get("resource"),
                            data.get("id"),
                            data.get("values"),
                            remove=data.get("remove", False),
                        )
                except UnconfirmedApply as exc:
                    self.pending = (exc.session, exc.deadline)
                    self.cached_at = 0
                    return {**self._pending_status(), "unconfirmed": True}
                else:
                    self.pending = (session, time.monotonic() + 58)
            else:
                if not self.pending:
                    raise BlockingIOError
                rpc("uci", action, {"ubus_rpc_session": self.pending[0]})
                self.pending = None
            self.cached_at = 0
            return self._pending_status()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(24)
        self.cookie = None

    def log_message(self, *_):
        pass

    @property
    def state(self):
        return self.server.state

    def reply(self, status, content, mime="application/json"):
        self.send_response(status)
        if self.cookie is not None:
            secure = self.headers.get("Origin", "").startswith("https://")
            self.send_header(
                "Set-Cookie",
                f"lw_session={self.cookie}; Path=/api; HttpOnly; SameSite=Strict"
                + ("; Secure" if secure else "")
                + ("" if self.cookie else "; Max-Age=0"),
            )
        self.send_header("Content-Type", mime + ("" if mime == "image/svg+xml" else "; charset=utf-8"))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(content)

    def json(self, status, data):
        self.reply(status, json.dumps(data, ensure_ascii=False, allow_nan=False).encode())

    def token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return cookie["lw_session"].value if "lw_session" in cookie else None

    def accepted_host(self):
        return any(self.headers.get("Host") == urlsplit(origin).netloc for origin in self.state.origins)

    def serve_file(self, path):
        path = "index.html" if path == "/" else path[1:]
        if re.fullmatch(
            r"(?:index\.html|lantern\.svg|runtime\.json|assets/[a-zA-Z0-9_.-]+\.(?:js|css|svg))", path
        ):
            file = STATIC / path
            if file.is_file():
                return self.reply(
                    200, file.read_bytes(), mimetypes.guess_type(path)[0] or "application/octet-stream"
                )
        return self.json(404, {"error": "not_found"})

    def do_GET(self):
        self.handle_api(False)

    def do_POST(self):
        self.handle_api(True)

    def handle_api(self, write):
        try:
            if not self.accepted_host():
                return self.json(403, {"error": "forbidden"})
            request = urlsplit(self.path)
            path = request.path
            if not write and not path.startswith("/api/"):
                return self.serve_file(path)
            body = {}
            if write:
                origin = self.headers.get("Origin")
                if origin not in self.state.origins or urlsplit(origin).netloc != self.headers.get("Host"):
                    return self.json(403, {"error": "forbidden"})
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 4096 or self.headers.get_content_type() != "application/json":
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError
            access = self.state.access
            if write and path in ("/api/login", "/api/enroll") and access:
                first = path.endswith("/enroll")
                if first and urlsplit(self.headers["Origin"]).hostname not in {
                    "localhost",
                    "127.0.0.1",
                    "::1",
                }:
                    raise PermissionError
                self.cookie = access.login(body, first)
                return self.json(200, {"ok": True})
            authorized = not access or access.session(self.token())
            ready = not access or access.config.get("connected")
            if not write and path == "/api/session":
                return self.json(
                    200,
                    {
                        "demo": self.state.demo,
                        "auth": bool(access),
                        "loggedIn": authorized,
                        "enroll": bool(access and not access.config),
                        "connected": bool(ready and authorized),
                    },
                )
            if not authorized:
                return self.json(401, {"error": "unauthorized"})
            if write and access:
                if path == "/api/logout":
                    with access.lock:
                        access.sessions.pop(self.token(), None)
                    self.cookie = ""
                    return self.json(200, {"ok": True})
                if path == "/api/permissions":
                    with self.state.write_lock:
                        if self.state._pending_status()["pending"]:
                            raise BlockingIOError
                        self.state.writes = access.set_permissions(body)
                        with self.state.read_lock:
                            self.state.cached = None
                        return self.json(200, {"writes": self.state.writes})
                if path == "/api/discover":
                    return self.json(200, access.discover(body))
                if path == "/api/connect":
                    access.connect(body)
                    self.state.start()
                    return self.json(200, {"ok": True})
            if not ready:
                return self.json(409, {"error": "setup_required"})
            monitor = self.state.monitor
            if not write:
                if path == "/api/status":
                    return self.json(200, self.state.snapshot())
                if path == "/api/change":
                    return self.json(200, self.state.transaction_status())
                if path == "/api/ping":
                    return self.json(200, {"time": time.time()})
                if path == "/api/history" and monitor:
                    params = parse_qs(request.query, max_num_fields=35)
                    return self.json(
                        200,
                        monitor.history.query(int(params.get("range", ["900"])[0]), params.get("key", [])),
                    )
            else:
                actions = {
                    f"/api/{area}/{action}": action
                    for area in ("wifi", "change")
                    for action in ("apply", "confirm", "rollback")
                }
                if path in actions:
                    return self.json(
                        200, self.state.change(actions[path], body, wireless=path.startswith("/api/wifi/"))
                    )
                if monitor and path in ("/api/targets", "/api/diagnose"):
                    if not self.state.writes:
                        raise PermissionError
                    if path == "/api/targets":
                        monitor.configure(body)
                        return self.json(200, monitor.status())
                    if not self.state.diagnostic.acquire(False):
                        raise BlockingIOError
                    try:
                        target = probes.validate_target(body, monitor.sources, manual=True)
                        return self.json(200, probes.diagnose(target))
                    finally:
                        self.state.diagnostic.release()
            return self.json(404, {"error": "not_found"})
        except (ValueError, TypeError, UnicodeError):
            return self.json(400, {"error": "invalid_config"})
        except PermissionError:
            return self.json(403, {"error": "forbidden"})
        except BlockingIOError:
            return self.json(409, {"error": "pending_conflict"})
        except NotImplementedError:
            return self.json(501, {"error": "unsupported"})
        except (RouterError, OSError, SubprocessError, KeyError):
            return self.json(502, {"error": "router_unavailable"})


def main():
    parser = argparse.ArgumentParser(description="Launch the LanternWrt WebUI")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--router", action="store_true", help="preconfigured trusted loopback or authenticated proxy"
    )
    modes.add_argument(
        "--setup", metavar="DIR", help="use the first-run wizard and persist administrator state"
    )
    args = parser.parse_args()
    if args.router and not os.environ.get("LANTERN_SSH_TARGET"):
        parser.error("--router requires LANTERN_SSH_TARGET")
    if (
        args.router
        and args.bind not in ("127.0.0.1", "localhost")
        and os.environ.get("LANTERN_TRUSTED_PROXY") != "1"
    ):
        parser.error(
            "Non-loopback --router requires a private authenticated proxy and LANTERN_TRUSTED_PROXY=1"
        )
    origins = {f"http://127.0.0.1:{args.port}", f"http://localhost:{args.port}"}
    extra = os.environ.get("LANTERN_ORIGIN")
    if extra:
        parsed = urlsplit(extra)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
        ):
            parser.error("LANTERN_ORIGIN must be an HTTP(S) origin without a path")
        origins.add(extra)
    with ThreadingHTTPServer((args.bind, args.port), Handler) as server:
        state = server.state = State(not (args.router or args.setup), origins)
        if args.setup:
            state.access = Access(args.setup)
            os.environ.setdefault("LANTERN_DATABASE", str(Path(args.setup) / "monitor.sqlite"))
        if not state.access or state.access.config.get("connected"):
            state.start()
        print(f"LanternWrt listening on {args.bind}:{args.port}", flush=True)

        def terminate(*_):
            raise SystemExit(0)

        signal.signal(signal.SIGTERM, terminate)
        try:
            server.serve_forever()
        finally:
            if state.monitor:
                state.monitor.stop()


if __name__ == "__main__":
    main()
