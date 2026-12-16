"""Background sampling independent of browser activity. Store metrics, never router configs."""

import ipaddress
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import probes
from .router import RouterError, router_metrics

LOG = logging.getLogger(__name__)


# An aggregate is [sum, count, minimum, maximum, failed checks].
def aggregate(values):
    return {k: [v, 1, v, v, 0] if v is not None else [0, 0, None, None, 1] for k, v in values.items()}


def merge(bucket, values):
    for key, item in values.items():
        if key not in bucket:
            bucket[key] = item.copy()
            continue
        entry = bucket[key]
        if item[1]:
            entry[2] = min(entry[2], item[2]) if entry[1] else item[2]
            entry[3] = max(entry[3], item[3]) if entry[1] else item[3]
        entry[0] += item[0]
        entry[1] += item[1]
        entry[4] += item[4]


def fold(rows, seconds, wanted=None):
    result = {}
    for ts, encoded in rows:
        bucket = result.setdefault(ts // seconds * seconds, {})
        metrics = json.loads(zlib.decompress(encoded) if isinstance(encoded, bytes) else encoded)
        if wanted is not None:
            metrics = {k: v for k, v in metrics.items() if k in wanted}
        merge(bucket, metrics)
    return result


def metrics(previous, data):
    stats = {}
    for radio in data.get("wifi") or ():
        for attr in ("signal", "noise", "bitrate", "busy", "retries", "failed"):
            value = radio.get(attr)
            if isinstance(value, (int, float)):
                stats[f"{attr}:{radio['id']}"] = value
    for peer in data.get("stations") or ():
        if isinstance(peer.get("signal"), int):
            stats["rssi:" + peer["mac"].lower()] = peer["signal"]
        for direction in ("rx", "tx"):
            rate = (peer.get(direction) or {}).get("rate")
            if isinstance(rate, (int, float)) and rate > 0:
                stats["phy-" + direction + ":" + peer["mac"].lower()] = rate * 1000
    if not previous:
        return stats
    elapsed = data["sampledAt"] - previous["sampledAt"]
    if not 0 < elapsed < 60 or (data.get("uptime") or 0) < (previous.get("uptime") or 0):
        return stats
    for dev, pair in data["counters"].items():
        before = previous["counters"].get(dev)
        if before is None:
            continue
        for i, direction in enumerate(("rx", "tx")):
            delta = pair[i] - before[i]
            if delta >= 0:
                stats[direction + ":" + dev] = round(delta * 8 / elapsed)
                stats[direction + "Bytes:" + dev] = delta
    cpu = [b - a for a, b in zip(previous["cpu"], data["cpu"])]
    if len(cpu) >= 4 and sum(cpu) > 0 and min(cpu) >= 0:
        stats["cpu"] = round(100 * (sum(cpu) - sum(cpu[3:5])) / sum(cpu), 1)
    return stats


class History:
    def __init__(self, path=":memory:"):
        self.persistent = str(path) != ":memory:"
        self.lock = threading.RLock()
        self.path = Path(path).resolve() if self.persistent else None
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.executescript("""
          PRAGMA journal_mode=WAL;
          PRAGMA synchronous=NORMAL;
          CREATE TABLE IF NOT EXISTS samples (ts INTEGER PRIMARY KEY, data TEXT);
          CREATE TABLE IF NOT EXISTS archive (ts INTEGER PRIMARY KEY, data TEXT);
          CREATE TABLE IF NOT EXISTS events (ts INTEGER, kind TEXT, name TEXT, duration INTEGER);
          CREATE INDEX IF NOT EXISTS event_time ON events(ts);
          CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT);
        """)
        self.last_cleanup = 0

    def get(self, name, default):
        with self.lock:
            row = self.db.execute("SELECT value FROM settings WHERE name=?", (name,)).fetchone()
            return json.loads(row[0]) if row else default

    def set(self, name, value):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (name, json.dumps(value)))

    def save(self, now, stats, events):
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO samples VALUES (?,?)",
                (now, json.dumps(aggregate(stats), separators=(",", ":"))),
            )
            self.db.executemany("INSERT INTO events VALUES (?,?,?,?)", events)
            if now - self.last_cleanup >= 300:
                # Never split a five-minute bucket across the hot and cold tables.
                cutoff = now // 300 * 300 - 3600
                if self.persistent:
                    old = self.db.execute(
                        "SELECT ts,data FROM samples WHERE ts < ? AND ts >= ?", (cutoff, now - 30 * 86400)
                    )
                    self.db.executemany(
                        "INSERT OR REPLACE INTO archive VALUES (?,?)",
                        (
                            (t, zlib.compress(json.dumps(v, separators=(",", ":")).encode(), 1))
                            for t, v in fold(old, 300).items()
                        ),
                    )
                    self.db.execute("DELETE FROM archive WHERE ts < ?", (now - 30 * 86400,))
                self.db.execute("DELETE FROM samples WHERE ts < ?", (cutoff,))
                self.db.execute(
                    "DELETE FROM events WHERE ts < ?", (now - (90 * 86400 if self.persistent else 3600),)
                )
                self.last_cleanup = now

    def query(self, seconds, keys, now=None):
        if (
            seconds not in (900, 3600, 86400, 604800, 2592000)
            or not 1 <= len(keys) <= 30
            or any(not isinstance(k, str) or not 1 <= len(k) <= 256 for k in keys)
        ):
            raise ValueError
        end = int(now or time.time())
        start = end - seconds
        step = {900: 5, 3600: 10, 86400: 300, 604800: 1800, 2592000: 7200}[seconds]
        wanted = set(keys)

        def read(db):
            events = db.execute(
                "SELECT * FROM events WHERE ts BETWEEN ? AND ? ORDER BY ts DESC LIMIT 100", (start, end)
            ).fetchall()
            rows = db.execute(
                """SELECT ts,data FROM archive WHERE ts BETWEEN ? AND ?
                UNION ALL SELECT ts,data FROM samples WHERE ts BETWEEN ? AND ? ORDER BY ts""",
                (start, end, start, end),
            )
            return fold(rows, step, wanted), events

        if self.path:
            # WAL gives long queries a stable snapshot without holding the sampler lock.
            db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
            try:
                db.execute("BEGIN")
                values, events = read(db)
            finally:
                db.close()
        else:
            with self.lock:
                values, events = read(self.db)
        return {"step": step, "points": list(values.items()), "events": events, "persistent": self.persistent}


class Watch:
    """Edge-triggered events with hysteresis. Two misses are not an outage."""

    def __init__(self):
        self.since = {}
        self.count = {}

    def observe(self, now, kind, name, failed, threshold=3):
        key = (kind, name)
        if failed:
            self.count[key] = self.count.get(key, 0) + 1
            if self.count[key] == threshold:
                self.since[key] = now
                return [(now, kind, name, None)]
        else:
            self.count.pop(key, None)
            if key in self.since:
                return [(now, "recovered:" + kind, name, now - self.since.pop(key))]
        return []


class Monitor:
    def __init__(self, state, db=None):
        self.state = state
        self.previous = None
        self.watch = Watch()
        self.history = db or History(os.getenv("LANTERN_DATABASE") or ":memory:")
        self.lock = threading.Lock()
        self.last_result = {}
        self.sources = []
        self.wireless = {}
        self.previous_radio = {}
        self.remote = os.environ.get("LANTERN_ROUTER_PROBES") == "1"
        self.router_address = os.environ.get("LANTERN_ROUTER_ADDRESS")
        if self.router_address:
            self.router_address = str(ipaddress.ip_address(self.router_address))
        self.stop_event = threading.Event()
        self.worker = None

    def targets(self):
        disabled = self.history.get("disabled", [])
        return [{**t, "disabled": t["id"] in disabled} for t in self.sources] + self.history.get("custom", [])

    def configure(self, request):
        with self.lock:
            items = self.history.get("custom", [])
            action = request.get("action")
            if action == "add":
                target = probes.validate_target(request.get("target"), self.sources)
                if len(items) >= 8 or any(t["id"] == target["id"] for t in items):
                    raise ValueError
                items.append(target)
            elif action in ("remove", "toggle"):
                target = next((t for t in self.targets() if t["id"] == request.get("id")), None)
                if target is None:
                    raise ValueError
                if target.get("auto"):
                    if action == "remove":
                        raise ValueError
                    disabled = set(self.history.get("disabled", []))
                    disabled.symmetric_difference_update({target["id"]})
                    self.history.set("disabled", sorted(disabled))
                    return
                if action == "toggle":
                    for item in items:
                        if item["id"] == target["id"]:
                            item["disabled"] = not item.get("disabled")
                else:
                    items = [item for item in items if item["id"] != target["id"]]
            else:
                raise ValueError
            self.history.set("custom", items)

    def status(self):
        with self.lock:
            return {
                "targets": self.targets(),
                "results": self.last_result,
                "source": "server",
                "persistent": self.history.persistent,
                "trace": bool(shutil.which("traceroute")),
                "period": 5,
                "wireless": self.wireless,
            }

    def endpoints(self, data):
        targets = []
        if self.router_address:
            targets.append(
                {
                    "id": "router-lan",
                    "label": data["board"].get("hostname") or "OpenWrt",
                    "address": self.router_address,
                    "kind": "icmp",
                    "port": 0,
                    "auto": True,
                }
            )
        for item in probes.automatic(data)[:8]:
            if self.remote:
                # Container bridge ranges may shadow the router's private DNS servers.
                targets.append({**item, "id": "router-" + item["id"], "source": "router"})
                if item["kind"] == "dns":
                    continue
            targets.append(item)
        return targets

    def radio_stats(self, radios, stats):
        values = {}
        for name, counts in radios.items():
            last = self.previous_radio.get(name, {})
            delta = {k: v - last[k] for k, v in counts.items() if k in last and v >= last[k]}
            normalized = {k: delta[k] for k in ("retries", "failed", "packets") if k in delta}
            if delta.get("active", 0) > 0 and "busy" in delta and delta["busy"] <= delta["active"]:
                normalized["busy"] = round(100 * delta["busy"] / delta["active"], 1)
            for k, v in normalized.items():
                stats[k + ":" + name] = v
            values[name] = normalized
        self.previous_radio = radios
        self.wireless = values

    def tick(self, pool):
        try:
            data = self.state.status()
        except (RouterError, ValueError, KeyError, OSError):
            data = None
        now = int(time.time())
        events = self.watch.observe(now, "collector", "OpenWrt", data is None)
        stats = {}
        if data is not None and (not self.previous or data["sampledAt"] != self.previous["sampledAt"]):
            stats = metrics(self.previous, data)
            if self.previous:
                prev = {i["name"]: i.get("up") for i in self.previous["interfaces"]}
                for item in data["interfaces"]:
                    name = item["name"]
                    up = item.get("up")
                    if up is not None and prev.get(name) is not None and up != prev[name]:
                        events.extend(self.watch.observe(now, "link", name, not up, 1))
            for w in data.get("wifi") or ():
                if w.get("mode") == "sta" and w.get("up") and w.get("signal") is not None:
                    events.extend(self.watch.observe(now, "signal", w["id"], w["signal"] < -75))
            self.previous = data
            with self.lock:
                self.sources = self.endpoints(data)
        targets = self.targets()
        remote = (
            pool.submit(router_metrics, [t["id"] for t in targets if t.get("disabled") and t.get("auto")])
            if self.remote and data
            else None
        )
        work = {
            t["id"]: pool.submit(probes.check, t)
            for t in targets
            if not t.get("disabled") and t.get("source") != "router"
        }
        if remote:
            try:
                remote_data = remote.result()
            except (RouterError, ValueError, OSError):
                remote_data = {}
            self.radio_stats(remote_data.get("radios", {}), stats)
            for target in targets:
                key = target["id"]
                if target.get("source") == "router" and not target.get("disabled"):
                    work[key] = None
        last = {}
        for key, job in work.items():
            try:
                if job is None:
                    result = remote_data["values"][key.removeprefix("router-")]
                else:
                    result = job.result()
            except (NotImplementedError, KeyError):
                last[key] = {"unsupported": True}
                continue
            result = None if result is None else round(result, 2)
            stats["probe:" + key] = result
            last[key] = {"ms": result, "time": now}
            events.extend(self.watch.observe(now, "timeout", key, result is None))
            if result is not None:
                events.extend(self.watch.observe(now, "latency", key, result >= 150))
        with self.lock:
            self.last_result = last
        self.history.save(now, stats, events)

    def start(self):
        def run():
            with ThreadPoolExecutor(max_workers=8) as pool:
                while not self.stop_event.is_set():
                    started = time.monotonic()
                    try:
                        self.tick(pool)
                    except (
                        RouterError,
                        sqlite3.Error,
                        OSError,
                        ValueError,
                        TypeError,
                        KeyError,
                        ArithmeticError,
                        IndexError,
                    ) as exc:
                        LOG.warning("Sampler failed (%s)", type(exc).__name__)
                    self.stop_event.wait(max(0.25, 5 - (time.monotonic() - started)))

        self.worker = threading.Thread(target=run, daemon=True, name="monitor")
        self.worker.start()

    def stop(self):
        self.stop_event.set()
        if self.worker:
            self.worker.join(timeout=20)
            if not self.worker.is_alive():
                with self.history.lock:
                    self.history.db.close()
