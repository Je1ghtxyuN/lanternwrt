import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from lanternwrt.configuration import build_change
from lanternwrt.monitor import History, Monitor, Watch, aggregate, fold, metrics
from lanternwrt.probes import automatic, validate_target
from lanternwrt.router import RouterError
from lanternwrt.server import State
from lanternwrt.telemetry import neighbor_status

DEMO = Path(__file__).parents[1] / "lanternwrt/demo.json"


class HistoryTests(unittest.TestCase):
    def test_rollup_keeps_loss_peaks_and_gaps(self):
        rows = [
            (n, json.dumps(aggregate(values)))
            for n, values in [(5, {"a": 1, "b": 2}), (10, {"a": 100}), (15, {"a": None}), (65, {"a": 0})]
        ]
        result = fold(rows, 30, {"a"})
        self.assertEqual(result, {0: {"a": [101, 2, 1, 100, 1]}, 60: {"a": [0, 1, 0, 0, 0]}})

    def test_retention_between_restarts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metrics.sqlite"
            store = History(path)
            initial = 1700000100
            store.save(initial, {"rx:a": 1}, [(initial, "latency", "a", None)])
            store.save(initial + 5, {"rx:a": 200}, [])
            store.save(initial + 86400 + 300, {"rx:a": 4}, [])
            store.set("disabled", ["auto"])
            store.db.close()
            db = History(path)
            self.assertEqual(db.get("disabled", []), ["auto"])
            interval = db.query(604800, ["rx:a"], now=initial + 87000)
            self.assertEqual(sum(row["rx:a"][1] for _, row in interval["points"]), 3)
            self.assertEqual(interval["points"][0][1]["rx:a"][3], 200)
            self.assertEqual(len(interval["events"]), 1)
            db.save(initial + 86400 * 32, {"rx:a": 6}, [])
            self.assertEqual(db.db.execute("select count(*) from archive").fetchone()[0], 0)
            db.db.close()

    def test_long_range_compacts_without_changing_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = History(Path(tmp) / "db")
            self.addCleanup(db.db.close)
            t = 1700000100
            for i in range(840):
                db.save(t + 5 * i, {"latency": None if i % 11 == 0 else i, "unused": 1}, [])
            end = t + 4200
            day = db.query(86400, ["latency"], now=end)
            self.assertEqual(day["step"], 300)
            values = [m["latency"] for _, m in day["points"]]
            self.assertEqual(sum(row[1] + row[4] for row in values), 840)
            self.assertEqual(sum(row[4] for row in values), 77)
            self.assertEqual(max(row[3] for row in values), 839)
            self.assertTrue(all("unused" not in m for _, m in day["points"]))
            self.assertLessEqual(db.db.execute("SELECT count(*) FROM samples").fetchone()[0], 780)
            self.assertEqual(db.query(900, ["latency"], now=end)["step"], 5)

    def test_counter_deltas_and_reset(self):
        old = {"sampledAt": 10, "uptime": 1, "counters": {"eth1": [100, 200]}, "cpu": [1, 0, 0, 1]}
        new = {"sampledAt": 15, "uptime": 6, "counters": {"eth1": [150, 300]}, "cpu": [3, 0, 0, 9]}
        self.assertEqual(
            metrics(old, new),
            {"rx:eth1": 80, "tx:eth1": 160, "rxBytes:eth1": 50, "txBytes:eth1": 100, "cpu": 20},
        )
        self.assertEqual(metrics(old, {**new, "uptime": 0}), {})
        self.assertNotIn("tx:eth1", metrics(old, {**new, "counters": {"eth1": [9, 10]}}))
        self.assertFalse(metrics(old, {**new, "sampledAt": 9000}))

    def test_watch_recovery_only_after_three_failures(self):
        watch = Watch()
        observations = [watch.observe(ts, "timeout", "test", ts < 6) for ts in range(8)]
        self.assertEqual(observations[2], [(2, "timeout", "test", None)])
        self.assertEqual(observations[6], [(6, "recovered:timeout", "test", 4)])
        self.assertEqual(sum(map(len, observations)), 2)


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(DEMO.read_text())
        self.snapshot["sampledAt"] = 1000000
        self.store = History()
        self.addCleanup(self.store.db.close)

    def test_bad_target_never_becomes_a_request(self):
        for address in [
            "127.0.0.1",
            "169.254.169.254",
            "::1",
            "10.1.2.3",
            "::ffff:127.0.0.1",
            "example.org",
            "198.51.100.3;echo",
            "224.0.0.1",
        ]:
            with self.subTest(address=address), self.assertRaises(ValueError):
                validate_target({"address": address, "label": "test", "kind": "http"}, [])
        with self.assertRaises(ValueError):
            validate_target({"address": "1.1.1.1", "kind": "tcp", "label": "test", "port": 70000}, [])
        with patch.dict(os.environ, {"LANTERN_PROBE_ALLOW": "10.1.2.3"}):
            target = validate_target({"address": "10.1.2.3", "label": "test", "kind": "tcp", "port": 80}, [])
            self.assertEqual(target["port"], 80)

    def test_automatic_targets_on_custom_and_down_interfaces(self):
        rows = automatic(
            {
                "interfaces": [
                    {"name": "x", "up": False, "dns": ["1.1.1.1"]},
                    {
                        "name": "fiber",
                        "up": True,
                        "gateways": ["fe80::1", "192.0.2.1"],
                        "dns": ["2001:db8::53"],
                    },
                ]
            }
        )
        self.assertEqual([t["label"] for t in rows], ["fiber", "fiber"])
        self.assertEqual([t["kind"] for t in rows], ["icmp", "dns"])

    @patch("lanternwrt.monitor.probes.check", return_value=3)
    @patch("lanternwrt.monitor.router_metrics")
    def test_separate_router_and_server_path(self, remote, local):
        with patch.dict(os.environ, {"LANTERN_ROUTER_PROBES": "1"}):
            monitor = Monitor(SimpleNamespace(status=lambda: self.snapshot), self.store)
        remote.return_value = {
            "values": {"icmp-192.0.2.1": 15, "dns-192.0.2.53": 9},
            "radios": {"radio": {"active": 100, "busy": 50, "failed": 23}},
        }
        with ThreadPoolExecutor(max_workers=2) as pool:
            monitor.tick(pool)
            remote.return_value["radios"] = {"radio": {"active": 200, "busy": 80, "failed": 26}}
            monitor.tick(pool)
            self.assertEqual(monitor.status()["wireless"]["radio"], {"busy": 30, "failed": 3})
            self.assertTrue(all(a.args[0]["kind"] != "dns" for a in local.call_args_list))
            self.assertEqual(monitor.last_result["router-dns-192.0.2.53"]["ms"], 9)
            self.assertEqual(monitor.last_result["icmp-192.0.2.1"]["ms"], 3)
            self.assertEqual(monitor.last_result["router-icmp-192.0.2.1"]["ms"], 15)
            remote.side_effect = RouterError
            monitor.tick(pool)
            self.assertTrue(monitor.last_result["router-dns-192.0.2.53"]["unsupported"])

    @patch("lanternwrt.server.read_router")
    def test_offline_snapshot_keeps_last_timestamp(self, read):
        state = State(False, set())
        read.return_value = self.snapshot
        first = state.snapshot()
        state.cached_at = 0
        read.side_effect = RouterError
        offline = state.snapshot()
        self.assertTrue(offline["stale"])
        self.assertEqual(offline["sampledAt"], first["sampledAt"])
        with self.assertRaises(RouterError):
            state.status()
        read.side_effect = None
        self.assertFalse(state.snapshot().get("stale"))
        with self.assertRaises(RouterError):
            read.side_effect = RouterError
            State(False, set()).snapshot()

    def test_neighbor_evidence(self):
        self.assertEqual(
            neighbor_status("192.0.2.8 dev br0 lladdr 02:00:00:00:01:01 STALE\nbad dev a lladdr"),
            [{"ip": "192.0.2.8", "mac": "02:00:00:00:01:01", "device": "br0", "state": "STALE"}],
        )

    def test_static_reservation(self):
        vals = {"name": "tablet", "mac": "02:00:00:00:00:01", "ip": "192.0.2.5"}
        entry = build_change("reservation", None, vals, {})
        self.assertEqual(entry.values["mac"], [vals["mac"]])
        with self.assertRaises(ValueError):
            build_change("reservation", None, vals, {"dhcp": {"a": {".type": "host", **vals}}})
        with self.assertRaises(ValueError):
            build_change("reservation", None, {**vals, "mac": "FF:FF:FF:FF:FF:FF"}, {})
        self.assertTrue(
            build_change("reservation", "lab", {}, {"dhcp": {"lab": {".type": "host"}}}, remove=True).remove
        )
