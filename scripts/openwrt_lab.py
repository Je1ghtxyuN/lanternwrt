"""Regression checks for disposable OpenWrt x86/64 guests, never for live routers."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

ROUTE = {"interface": "lan", "target": "198.51.100.0/24", "gateway": "192.168.1.11"}
LEASE = {"name": "lantern-test", "ip": "192.168.1.77", "mac": "02:00:00:44:66:ac"}


def check(port, password, exercise_writes):
    origin = f"http://127.0.0.1:{port}"
    client = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def api(path, data=None, status=200, source=origin):
        req = Request(
            origin + "/cgi-bin/lantern/" + path,
            json.dumps(data or {}).encode(),
            {"Content-Type": "application/json", "Origin": source},
        )
        try:
            response = client.open(req, timeout=25)
        except HTTPError as e:
            response = e
        with response:
            if response.status != status:
                raise AssertionError(f"{port} {path}: expected {status}, received {response.status}")
            return json.load(response)

    api("status", status=401)
    api("status", status=403, source="https://example.invalid")
    api("login", {"password": password})
    if not api("session")["loggedIn"]:
        raise AssertionError("Login failed")
    initial = api("status")
    if not initial["board"]["model"].startswith("QEMU"):
        raise RuntimeError("A disposable QEMU machine is required")
    if any("key" in w for w in initial["wifi"] or []):
        raise AssertionError("Unexpected key in telemetry")
    api("history", {"range": 900, "keys": ["cpu", "rx:eth0"]})
    if exercise_writes:
        if not initial["writes"] or api("change")["pending"]:
            raise RuntimeError("Expected a writable guest with no pending transaction")
        api(
            "change/apply",
            {"resource": "interface", "id": "loopback", "values": {"ipaddr": "127.0.0.1/8"}},
            400,
        )
        for resource, package, field, values in (
            ("reservation", "dhcp", "ip", LEASE),
            ("route", "network", "target", ROUTE),
        ):

            def rows(pkg=package, key=field, wanted=values[field]):
                return [r for r in api("status")["configs"][pkg] if r.get(key) == wanted]

            if rows():
                raise RuntimeError("Refusing to overwrite an existing test entry")
            create = {"resource": resource, "values": values}
            api("change/apply", create)
            api("change/apply", create, 409)
            api("change/rollback")
            time.sleep(2)
            if rows():
                raise AssertionError(f"Manual rollback failed for {resource}")
            api("change/apply", create)
            api("change/confirm")
            time.sleep(2)
            [row] = rows()
            api("change/apply", {"resource": resource, "id": row["id"], "remove": True, "values": {}})
            api("change/confirm")
            if rows():
                raise AssertionError(f"Removal failed for {resource}")
        api("change/apply", {"resource": "route", "values": ROUTE})
        if not api("change")["pending"]:
            raise AssertionError("No pending rollback")
        print(
            port, "Manual rollback, conflict, confirmation and removal passed. Waiting for rpcd.", flush=True
        )
        time.sleep(65)
        if api("change")["pending"] or any(
            r.get("target") == ROUTE["target"] for r in api("status")["configs"]["network"]
        ):
            raise AssertionError("Automatic rollback failed")
    api("logout")
    api("status", status=401)
    print(port, "passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--secret-file", type=Path, required=True)
    parser.add_argument(
        "--exercise-writes",
        action="store_true",
        help="Stage and roll back changes in two disposable test guests",
    )
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(check, port, args.secret_file.read_text().strip(), args.exercise_writes)
            for port in (22480, 22580)
        ]
        for job in jobs:
            job.result()
