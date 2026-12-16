"""Expose a loopback LanternWrt instance to the owner's Tailscale devices."""

import argparse
import json
import subprocess
import time
from functools import lru_cache
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Network

TAILNET = IPv4Network("100.64.0.0/10")


@lru_cache(maxsize=64)
def peer_owner(address, interval):
    try:
        result = subprocess.run(
            ["tailscale", "whois", "--json", address], check=True, capture_output=True, text=True, timeout=3
        )
        return str(json.loads(result.stdout)["UserProfile"]["ID"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None


class Proxy(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *_):
        pass

    def relay(self):
        host = self.headers.get("Host")
        address = self.client_address[0]
        if (
            host != self.server.host
            or IPv4Address(address) not in TAILNET
            or peer_owner(address, int(time.monotonic() // 15)) != self.server.owner
        ):
            self.send_error(403)
            return
        if not self.path.startswith("/") or self.path.startswith("//"):
            self.send_error(400)
            return
        local = f"127.0.0.1:{self.server.backend}"
        headers = {"Host": local}
        body = None
        if self.command == "POST":
            if self.headers.get("Origin") != "http://" + host:
                self.send_error(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 4096 or self.headers.get_content_type() != "application/json":
                    raise ValueError
                body = self.rfile.read(size)
            except (ValueError, OSError):
                self.send_error(400)
                return
            headers.update({"Origin": "http://" + local, "Content-Type": "application/json"})
        backend = HTTPConnection("127.0.0.1", self.server.backend, timeout=35)
        try:
            backend.request(self.command, self.path, body=body, headers=headers)
            response = backend.getresponse()
            content = response.read()
        except OSError:
            self.send_error(502)
            return
        finally:
            backend.close()
        self.send_response(response.status)
        for name in (
            "Content-Type",
            "Cache-Control",
            "Content-Security-Policy",
            "X-Content-Type-Options",
            "Referrer-Policy",
        ):
            if response.getheader(name):
                self.send_header(name, response.getheader(name))
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    do_GET = relay
    do_POST = relay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", type=IPv4Address, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--backend", type=int, required=True)
    parser.add_argument("--owner", required=True)
    args = parser.parse_args()
    if args.bind not in TAILNET or not args.owner.isdecimal():
        parser.error("a Tailscale IPv4 address and numeric Tailscale user ID are required")
    with ThreadingHTTPServer((str(args.bind), args.port), Proxy) as server:
        server.host = f"{args.bind}:{args.port}"
        server.backend = args.backend
        server.owner = args.owner
        print(f"LanternWrt tailnet proxy listening on {server.host}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
