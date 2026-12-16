"""Small, bounded endpoint checks. Never forward credentials, follow redirects or scan ranges."""

import http.client
import ipaddress
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import time


def automatic(data):
    # Preserve interface names and address families. PPP links may have no next hop.
    result = []
    for iface in data["interfaces"]:
        if iface.get("up") is not True:
            continue
        for group in ("gateways", "dns"):
            for addr in iface.get(group, []):
                try:
                    ip = ipaddress.ip_address(addr)
                except ValueError:
                    continue
                if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_link_local:
                    continue
                kind = "icmp" if group == "gateways" else "dns"
                if any(t["address"] == str(ip) and t["kind"] == kind for t in result):
                    continue
                result.append(
                    {
                        "id": f"{kind}-{ip}",
                        "label": iface["name"],
                        "kind": kind,
                        "address": str(ip),
                        "auto": True,
                        "port": 53 if kind == "dns" else 0,
                    }
                )
    return result


def validate_target(spec, defaults, *, manual=False):
    if not isinstance(spec, dict):
        raise TypeError
    address, kind, label = (spec.get(k) for k in ("address", "kind", "label"))
    if not isinstance(address, str) or "%" in address or not isinstance(kind, str):
        raise ValueError
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    exceptions = os.getenv("LANTERN_PROBE_ALLOW", "").split(",")
    if (
        ip.is_multicast
        or ip.is_unspecified
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or (
            not ip.is_global
            and str(ip) not in exceptions
            and not any(
                target["address"] == str(ip) and (kind == target["kind"] or kind in ("icmp", "trace"))
                for target in defaults
            )
        )
    ):
        raise ValueError("not an allowed probe target")
    if kind not in ("icmp", "dns", "tcp", "http", "https") and not (manual and kind == "trace"):
        raise ValueError
    if not isinstance(label, str) or not 1 <= len(label.strip()) <= 48 or not label.isprintable():
        raise ValueError
    port = {"icmp": 0, "trace": 0, "dns": 53, "http": 80, "https": 443}.get(kind, spec.get("port"))
    if kind == "tcp" and (type(port) is not int or not 1 <= port <= 65535):
        raise ValueError
    return {
        "id": f"{kind}-{ip}-{port}",
        "label": label.strip(),
        "address": str(ip),
        "kind": kind,
        "port": port,
    }


def icmp(address):
    v6 = ":" in address
    try:
        sock = socket.socket(
            socket.AF_INET6 if v6 else socket.AF_INET,
            socket.SOCK_DGRAM,
            socket.IPPROTO_ICMPV6 if v6 else socket.IPPROTO_ICMP,
        )
    except OSError:
        if not shutil.which("ping"):
            raise NotImplementedError
        result = subprocess.run(
            ["ping", "-n", "-c", "1", "-W", "2", address],
            timeout=4,
            check=False,
            capture_output=True,
            env={**os.environ, "LC_ALL": "C"},
        )
        match = re.search(rb"time[=<]([\d.]+)", result.stdout)
        if result.returncode == 2:
            raise NotImplementedError
        return float(match[1]) if match else None
    with sock:
        sock.settimeout(2)
        sock.connect((address, 0))
        payload = secrets.token_bytes(16)
        packet = struct.pack("!BBHHH", 128 if v6 else 8, 0, 0, 0, 1) + payload
        checksum = sum(struct.unpack("!12H", packet))
        while checksum > 65535:
            checksum = (checksum & 65535) + (checksum >> 16)
        packet = packet[:2] + struct.pack("!H", ~checksum & 65535) + packet[4:]
        begin = time.monotonic()
        sock.send(packet)
        while True:
            sock.settimeout(max(0.001, 2 - (time.monotonic() - begin)))
            reply = sock.recv(1024)
            if len(reply) >= 24 and reply.endswith(payload) and reply[-24] == (129 if v6 else 0):
                return (time.monotonic() - begin) * 1000
            if time.monotonic() - begin > 2:
                return None


def check(target):
    """Milliseconds on success, None on failure. Unsupported tools are not packet loss."""
    kind, address, port = (target[k] for k in ("kind", "address", "port"))
    try:
        if kind == "icmp":
            return icmp(address)
        start = time.monotonic()
        if kind == "dns":
            # Root NS query avoids sending third-party test names or client data.
            query = secrets.token_bytes(2) + bytes.fromhex("010000010000000000000000020001")
            with socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(2)
                s.connect((address, 53))
                s.send(query)
                reply = s.recv(4096)
                if len(reply) < 12 or reply[:2] != query[:2] or not reply[2] & 128 or reply[3] & 15:
                    return None
        elif kind == "tcp":
            with socket.create_connection((address, port), timeout=2):
                pass
        elif kind in ("http", "https"):
            client = http.client.HTTPSConnection if kind == "https" else http.client.HTTPConnection
            conn = client(address, port, timeout=3)
            try:
                conn.request("HEAD", "/")
                if conn.getresponse().status >= 400:
                    return None
            finally:
                conn.close()
        else:
            raise ValueError
        return (time.monotonic() - start) * 1000
    except (OSError, subprocess.TimeoutExpired, http.client.HTTPException):
        return None


def diagnose(target):
    if target["kind"] == "trace":
        if not shutil.which("traceroute"):
            raise NotImplementedError
        try:
            result = subprocess.run(
                ["traceroute", "-n", "-q", "1", "-w", "1", "-m", "10", target["address"]],
                capture_output=True,
                text=True,
                check=False,
                timeout=12,
            )
            return {"trace": result.stdout[:4096], "failed": result.returncode != 0}
        except subprocess.TimeoutExpired:
            return {"trace": "", "failed": True}
    value = check(target)
    return {"ms": round(value, 2) if value is not None else None, "failed": value is None}
