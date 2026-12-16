import http.client
import json
import os
import secrets
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from lanternwrt.access import Access, endpoint
from lanternwrt.server import Handler, State, ThreadingHTTPServer


class AccessTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.password = secrets.token_urlsafe(24)
        self.env = patch.dict(os.environ, {})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.access = Access(self.path)

    def test_pin_required_and_credentials_not_persisted(self):
        token = self.access.login({"password": self.password}, True)
        self.assertTrue(self.access.session(token))
        with self.assertRaises(PermissionError):
            self.access.login({"password": self.password}, True)
        self.access.candidate = ("router.example", 22, "verified", "-4", "pin")
        body = {"host": "router.example", "port": 22, "restricted": True, "fingerprint": "wrong"}
        with self.assertRaises(PermissionError):
            self.access.connect(body)
        with patch("lanternwrt.access.read_router"):
            self.access.connect({**body, "fingerprint": "verified"})
        self.assertNotIn(self.password, (self.path / "admin.json").read_text())
        self.assertFalse(self.access.config["writes"])
        self.assertEqual((self.path / "admin.json").stat().st_mode & 0o777, 0o600)
        self.assertIn("StrictHostKeyChecking yes", (self.path / "ssh_config").read_text())
        restored = Access(self.path)
        self.assertFalse(restored.session(token))
        self.assertEqual(os.environ["LANTERN_ENABLE_WRITES"], "0")
        self.assertEqual(os.environ["LANTERN_RESTRICTED_RPC"], "1")

    def test_connection_rejects_invalid_address_or_port(self):
        for addr in ["127.0.0.1", "::1", "0.0.0.0", "foo\nHost test", "-X", "192.0.2.1%user", "foo.bar "]:
            with self.subTest(addr=addr), self.assertRaises((PermissionError, ValueError)):
                endpoint({"host": addr, "port": 22})
        self.assertEqual(endpoint({"host": "2001:db8::1", "port": 23}), ("2001:db8::1", 23))

    def test_http_access_boundary_and_permission_switch(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        port = server.server_port
        host = f"127.0.0.1:{port}"
        origin = "http://" + host
        state = server.state = State(False, {origin, "https://example.org"})
        state.access = self.access
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        cookie = ""

        def call(path, expect, body=None, source=origin, server_host=host):
            nonlocal cookie
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            c.request(
                "POST" if body is not None else "GET",
                "/api/" + path,
                None if body is None else json.dumps(body),
                {"Host": server_host, "Origin": source, "Content-Type": "application/json", "Cookie": cookie},
            )
            r = c.getresponse()
            result = json.loads(r.read())
            c.close()
            self.assertEqual(r.status, expect, path)
            if r.getheader("Set-Cookie"):
                flags = r.getheader("Set-Cookie")
                self.assertIn("HttpOnly", flags)
                self.assertIn("SameSite=Strict", flags)
                cookie = flags.split(";")[0]
            return result

        cred = {"password": self.password}
        call("status", 401)
        call("enroll", 403, cred, "http://bad.example")
        call("enroll", 403, cred, "https://example.org", "example.org")
        call("enroll", 200, cred)
        self.assertFalse(call("session", 200)["connected"])
        call("status", 409)
        self.access.config.update(connected=True, writes=False, host="router.example", port=22)
        state.writes = False
        call("change/apply", 403, {})
        call("permissions", 403, {"password": self.password + "x", "writes": True})
        self.assertFalse(state.writes)
        call("permissions", 200, {**cred, "writes": True})
        self.assertTrue(state.writes)
        self.assertTrue(Access(self.path).config["writes"])
        state.pending = ("fake", float(10**11))
        call("permissions", 409, {**cred, "writes": False})
        state.pending = None
        call("permissions", 200, {**cred, "writes": False})
        self.assertFalse(state.writes)
        call("logout", 200, {})
        call("change", 401)
        call("session", 403, server_host="bad.example")
