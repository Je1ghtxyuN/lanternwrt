"""Local administrator enrollment and a pinned OpenSSH profile for self-hosted installs."""

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

from .router import read_router


def atomic(path, value):
    temp = path.with_suffix(".new")
    with temp.open("w") as file:
        os.chmod(temp, 0o600)
        file.write(value)
    temp.replace(path)


def hash_password(password, salt):
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        raise ValueError
    return hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 * 1024**2
    ).hex()


def endpoint(data):
    host, port = data.get("host"), data.get("port")
    if (
        type(port) is not int
        or not 1 <= port <= 65535
        or not isinstance(host, str)
        or len(host) > 253
        or "%" in host
    ):
        raise ValueError
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_multicast or ip.is_loopback or ip.is_unspecified or ip.is_link_local:
            raise PermissionError
        host = str(ip)
    except ValueError:
        if not all(
            re.fullmatch(r"[A-Za-z0-9](?:[-A-Za-z0-9]{0,61}[A-Za-z0-9])?", part) for part in host.split(".")
        ):
            raise ValueError
    return host, port


class Access:
    def __init__(self, path):
        self.root = Path(path).resolve()
        self.root.mkdir(mode=0o700, exist_ok=True, parents=True)
        self.lock = threading.RLock()
        self.sessions = {}
        self.attempts = []
        self.file = self.root / "admin.json"
        self.config = json.loads(self.file.read_text()) if self.file.exists() else {}
        self.candidate = None
        if self.config.get("connected"):
            self.activate()

    def activate(self):
        os.environ.update(
            LANTERN_SSH_CONFIG=str(self.root / "ssh_config"),
            LANTERN_SSH_TARGET="managed",
            LANTERN_ENABLE_WRITES="1" if self.config["writes"] else "0",
            LANTERN_RESTRICTED_RPC="1" if self.config.get("restricted") else "0",
        )

        if self.config.get("connected"):
            if self.config.get("restricted"):
                os.environ.setdefault("LANTERN_GATEWAY_V2", "1")
            # The dashboard only contacts the configured router and its own gateways/resolvers.
            os.environ.setdefault("LANTERN_ROUTER_PROBES", "1")
            try:
                ip = ipaddress.ip_address(self.config["host"])
            except ValueError:
                return
            os.environ.setdefault("LANTERN_ROUTER_ADDRESS", str(ip))

    def session(self, cookie):
        with self.lock:
            now = time.monotonic()
            self.sessions = {k: v for k, v in self.sessions.items() if now < v}
            return cookie in self.sessions

    def _verify(self, data, first):
        with self.lock:
            if first != (not self.config):
                raise PermissionError
            now = time.monotonic()
            self.attempts = [ts for ts in self.attempts if now - ts < 60]
            if len(self.attempts) >= 8:
                raise BlockingIOError
            self.attempts.append(now)
            salt = self.config.get("salt", secrets.token_hex(16))
            digest = hash_password(data.get("password"), salt)
            if first:
                self.config.update(salt=salt, digest=digest, connected=False)
                atomic(self.file, json.dumps(self.config))
            elif not hmac.compare_digest(self.config["digest"], digest):
                raise PermissionError
            self.attempts.clear()

    def set_permissions(self, data):
        with self.lock:
            if not self.config.get("connected") or type(data.get("writes")) is not bool:
                raise ValueError
            self._verify(data, False)
            next_config = {**self.config, "writes": data["writes"]}
            atomic(self.file, json.dumps(next_config))
            self.config = next_config
            self.activate()
            return self.config["writes"]

    def login(self, data, first):
        with self.lock:
            self._verify(data, first)
            now = time.monotonic()
            token = secrets.token_urlsafe(32)
            self.sessions[token] = now + 12 * 3600
            return token

    def identity(self):
        key = self.root / "identity"
        if not key.exists():
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key), "-C", "lanternwrt"],
                check=True,
                timeout=10,
                capture_output=True,
            )
        return key.with_suffix(".pub").read_text().strip()

    def discover(self, data):
        with self.lock:
            if self.config.get("connected"):
                raise PermissionError
            host, port = endpoint(data)
            self.candidate = None
            keys = {}
            for family in ["-6"] if ":" in host else ["-4", "-6"]:
                result = subprocess.run(
                    ["ssh-keyscan", family, "-T", "4", "-p", str(port), "-t", "ed25519,ecdsa,rsa", host],
                    timeout=7,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                keys = {
                    parts[1]: parts[2]
                    for line in result.stdout.splitlines()
                    if not line.startswith("#")
                    and len(parts := line.split()) == 3
                    and re.fullmatch("[a-zA-Z0-9+/=]+", parts[2])
                }
                if keys:
                    break
            kind = next((k for k in ["ssh-ed25519", "ecdsa-sha2-nistp256", "ssh-rsa"] if k in keys), None)
            if not kind:
                raise OSError
            fingerprint = "SHA256:" + base64.b64encode(
                hashlib.sha256(base64.b64decode(keys[kind])).digest()
            ).decode().rstrip("=")
            self.candidate = (host, port, fingerprint, family, f"lantern-device {kind} {keys[kind]}\n")
            return {"fingerprint": fingerprint, "kind": kind, "publicKey": self.identity()}

    def connect(self, data):
        with self.lock:
            if self.config.get("connected") or not self.candidate:
                raise PermissionError
            host, port, digest, family, key = self.candidate
            if (host, port) != endpoint(data) or digest != data.get("fingerprint"):
                raise PermissionError
            atomic(self.root / "known_hosts", key)
            if any(c in str(self.root) for c in '\n\r"%'):
                raise ValueError
            profile = f"""Host managed
    HostName {host}
    AddressFamily {"inet6" if family == "-6" else "inet"}
    Port {port}
    User root
    HostKeyAlias lantern-device
    IdentitiesOnly yes
    IdentityFile "{self.root}/identity"
    UserKnownHostsFile "{self.root}/known_hosts"
    GlobalKnownHostsFile /dev/null
    StrictHostKeyChecking yes
"""
            atomic(self.root / "ssh_config", profile)
            self.config.update(writes=data.get("writes") is True, restricted=data.get("restricted") is True)
            self.activate()
            read_router()
            self.config.update(connected=True, host=host, port=port, fingerprint=digest)
            atomic(self.file, json.dumps(self.config))
            self.activate()
            self.candidate = None
